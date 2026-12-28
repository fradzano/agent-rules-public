// OpenCode 2 plugin of the agent rules: runs the start check, hands its message to each session and registers our skills.
// It decides nothing. No hook may throw: OpenCode would refuse the message, with every other plugin of the person intact.

import { spawn } from "node:child_process"
import { existsSync, readFileSync, watchFile } from "node:fs"
import { mkdir, open } from "node:fs/promises"
import { homedir } from "node:os"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"

const KEY = "agent-rules" // one key, so that a later message replaces the earlier one
const CLONE = join(dirname(fileURLToPath(import.meta.url)), "..", "..") // this file lies in it
const PROGRAM = join(CLONE, "adapters", "common", "agent_rules.py")
const SIGNS = join(homedir(), ".agent-rules-local", "run")
const SKILLS = ["build", "delegate", "handoff", "intake", "repo", "request", "review", "unattended", "yardstick"].map(
  (name) => "ar-" + name,
)

// Milliseconds
const CHECK_LIMIT = 28000
const PROBE_LIMIT = 5000
const ANSWER_LIMIT = 5000 // one question to OpenCode
const WATCH_INTERVAL = 1000
const SAME_WAIT = 60000 // a session's first message this soon after a check that hung does not wait for the same again

/** An error whose message may stand in NO-CHECK; of any other only the type does, because it could name a path. */
class Reason extends Error {}
class OutOfTime extends Reason {}

const noCheck = (error) => {
  const reason = error instanceof Reason ? error.message : (error?.name ?? "unknown error")
  return (
    "Tell the person before your first result:\n" +
    `The start check did not run (${reason}). Whether the rules here are whole and current is not known.`
  )
}

const within = (promise, limit, what) => {
  let timer
  const late = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new OutOfTime(what + " ran out of time")), limit)
  })
  return Promise.race([promise, late]).finally(() => clearTimeout(timer))
}

// The program

const end = (child) => {
  try {
    if (process.platform === "win32") {
      // A `python3` on the path may be a launcher; the Python behind it has to end too.
      const taskkill = join(process.env.SystemRoot ?? "C:\\Windows", "System32", "taskkill.exe")
      const options = { stdio: "ignore", windowsHide: true }
      spawn(taskkill, ["/pid", String(child.pid), "/t", "/f"], options).on("error", () => child.kill())
    } else {
      process.kill(-child.pid, "SIGKILL")
    }
  } catch {
    child.kill("SIGKILL")
  }
}

/** Starts a program and gives back what it printed; rejects if it does not start or runs longer than the limit. */
const run = (command, input, limit) =>
  new Promise((resolve, reject) => {
    const child = spawn(command[0], command.slice(1), {
      cwd: homedir(), // Windows looks for programs in the current folder first
      detached: process.platform !== "win32", // a group of its own, so that `end` reaches all of it
      stdio: ["pipe", "pipe", "ignore"],
      windowsHide: true,
    })
    const timer = setTimeout(() => {
      reject(new OutOfTime("the program ran out of time"))
      end(child)
    }, limit)
    let output = ""
    child.on("error", () => {
      clearTimeout(timer)
      reject(new Reason("the program did not start"))
    })
    child.on("close", () => {
      clearTimeout(timer)
      resolve(output)
    })
    child.stdout.setEncoding("utf8")
    child.stdout.on("data", (part) => (output += part))
    child.stdin.on("error", () => {}) // the program may end without reading
    child.stdin.end(input)
  })

let python = null // the first that runs, kept while the server lives

const findPython = async () => {
  if (python) return python
  for (const command of [["python3"], ["python"], ["py", "-3"]]) {
    // The output counts, not only the exit code: on Windows a `python3` may do nothing but open the store.
    const probe = "import sys; sys.stdout.write(str(sys.version_info >= (3, 9)))"
    const answer = await run([...command, "-c", probe], "", PROBE_LIMIT).catch(() => "")
    if (answer === "True") return (python = command)
  }
  throw new Reason("no Python 3.9 or later runs here")
}

/** Runs the start check and gives back its message; throws if there is none. */
const check = async (event, session, given) => {
  if (!existsSync(PROGRAM)) throw new Reason("the program is missing")
  const command = [...(await findPython()), PROGRAM, "check", "--harness", "opencode", "--event", event]
  if (session) command.push("--session", session)
  const output = await run(command, JSON.stringify(given), CHECK_LIMIT).catch((error) => {
    python = null // it may be gone since; the next check looks again
    throw error
  })
  if (!output.trim()) throw new Reason("the program broke")
  let text
  try {
    text = JSON.parse(output).text
  } catch {}
  if (typeof text !== "string" || !text) throw new Reason("the program's answer is unreadable")
  return text
}

// The clone

/** The commit that is checked out. Git writes it last, so the files of a version are there when it changes. */
const head = () => {
  try {
    const text = readFileSync(join(CLONE, ".git", "HEAD"), "utf8").trim()
    return text.startsWith("ref: ") ? text + " " + readFileSync(join(CLONE, ".git", text.slice(5)), "utf8").trim() : text
  } catch {
    return ""
  }
}

/** A skill as the package holds it, or null if it cannot be read; the start check then says what is missing. */
const readSkill = (name) => {
  const path = join(CLONE, "skills", name, "SKILL.md")
  try {
    const [, matter, content] = readFileSync(path, "utf8").match(/^\uFEFF?---\r?\n([^]*?)\r?\n---\r?\n([^]*)$/)
    const value = (key) => {
      const text = matter.match(new RegExp(`^${key}:[ \\t]*(.*?)[ \\t]*$`, "m"))?.[1] ?? ""
      return text.startsWith('"') ? JSON.parse(text) : text
    }
    return { id: name, name: value("name") || name, description: value("description"), path, content }
  } catch {
    return null
  }
}

/** Registers each of our skills whose name nobody else has. OpenCode calls it again at every reload. */
const addSkills = (editor) => {
  for (const name of SKILLS) {
    try {
      if (editor.get(name) || editor.list().some((skill) => skill.name === name)) continue
      const skill = readSkill(name)
      if (skill) editor.add(skill)
    } catch {}
  }
}

/** The person's skills and ours that are in effect, for the check for names that exist twice; undefined if not known. */
const skillsInEffect = async (ctx) => {
  try {
    const { data } = await within(ctx.skill.list(), ANSWER_LIMIT, "the list of skills")
    return data.flatMap(({ id, name, path }) => [...new Set([id, name])].map((known) => ({ name: known, path })))
  } catch {
    return undefined // the check runs all the same, without the key
  }
}

// The plugin

/** Work for the session of an event that never throws into OpenCode. */
const guarded = (work) => async (event) => {
  try {
    if (event.sessionID) await work(event.sessionID)
  } catch {}
}

const setup = async (ctx) => {
  const cwd = ctx.location?.directory
  const told = new Map() // session -> commit that was checked out when its line was written
  const again = new Set() // sessions whose check was left out and is due with their next message
  let broken = null // what failed while loading; the sessions hear of it
  let hung = null // { error, until } of a check that ran out of time while loading

  const hasHistory = async (session) => {
    const messages = await within(ctx.session.context({ sessionID: session }), ANSWER_LIMIT, "the session's history")
    return messages.length > 0
  }

  /** Writes the session's line, at its first message since the server started and whenever the clone has moved since. */
  const tell = async (session) => {
    const now = head() // before the check, so that a move during it is not missed
    if (told.get(session) === now) return
    const known = told.has(session)
    told.set(session, now)
    let text
    try {
      if (broken) throw broken
      if (hung) {
        const { error, until } = hung
        hung = null
        if (Date.now() < until) {
          again.add(session)
          throw error
        }
      }
      const event = known || (await hasHistory(session)) ? "later" : "first"
      text = await check(event, session, { cwd, skills: await skillsInEffect(ctx) })
    } catch (error) {
      text = noCheck(error)
    }
    const entry = { sessionID: session, key: KEY, value: text }
    await within(ctx.session.instructions.entry.put(entry), ANSWER_LIMIT, "the message")
  }

  const tellAtMessage = async (session) => {
    if (again.delete(session)) told.delete(session)
    await tell(session)
  }

  const showLife = async (session) => {
    await mkdir(SIGNS, { recursive: true })
    const file = await open(join(SIGNS, "opencode-" + session), "a")
    try {
      const now = new Date()
      await file.utimes(now, now)
    } finally {
      await file.close()
    }
  }

  // The sessions here read the rules after this moment, so a newer version is taken now. What went wrong is said by the
  // check at each session's first message.
  await check("before", null, { cwd }).catch((error) => {
    if (error instanceof OutOfTime) hung = { error, until: Date.now() + SAME_WAIT }
  })

  try {
    let seen = head()
    await ctx.skill.transform(addSkills)
    // OpenCode does not notice changes in skills a plugin registered.
    watchFile(join(CLONE, ".git", "HEAD"), { interval: WATCH_INTERVAL, persistent: false }, () => {
      const now = head()
      if (now === seen) return
      seen = now
      Promise.resolve()
        .then(() => ctx.skill.reload())
        .catch(() => {})
    })
  } catch (error) {
    broken = error
  }

  try {
    // A line written here stands in the request that follows; one written before a model call stands in the one after it.
    await ctx.session.hook("prompt", guarded(tellAtMessage))
    await ctx.session.hook("context", async (event) => {
      await guarded(showLife)(event)
      await guarded(tell)(event)
    })
  } catch {}
}

export default { id: "agent-rules", setup }
