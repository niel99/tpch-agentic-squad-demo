# Design note: a data team made of AI agents

*A demo system: how the platform is put together and why it looks the way it does.*

---

## In one minute

- We built a small demo data platform where **the team members are AI agents**. Each one has a single job: define what finance or operations needs, build the tables, or check the numbers.
- The agents work in **three squads**: platform, finance and ops. Each squad **owns** its data products. Only the owner can change them, and everyone else has to ask.
- Every version of every product is **frozen once published**. Nobody edits a published table; a fix becomes a new version. That means a report someone ran last week still gives the same numbers today.
- A **release** bundles one version of every product that is known to fit together. It is checked by tests that compare products against each other, so finance and ops can't quietly disagree about how many orders exist.
- Checks are built in at every step: tests run inside every build, an independent analyst agent re-derives the numbers from raw data, and cross-product tests gate every release.

The data is the public TPC-H benchmark dataset: synthetic sales data for a wholesale supplier. The whole demo runs on one machine, with no servers or infrastructure to set up.

---

## 1. The problem

Take one raw sales database and several teams who need answers from it. Finance wants revenue, margin and outstanding orders. Operations wants delivery times and inventory health. The usual problems follow:

- **Two teams compute "revenue" differently** and bring different numbers to the same meeting.
- **Someone rebuilds a table while someone else is reading it**, and a report comes out half old and half new.
- **A fix to a shared table silently changes another team's numbers.**
- **Nobody checks the builder's work**, so a plausible but wrong number travels all the way to a decision.

Using AI agents makes these risks sharper, not smaller. Agents work fast, in parallel, and with confidence. So the system has to provide guardrails that a careful human team would otherwise keep in their heads.

---

## 2. The team

We split the work the way a good human data team would: the people who **decide what a number means** are not the people who **build it**, and neither are the people who **check it**.

| Agent | Squad | In plain words |
|---|---|---|
| **Financial analyst** | Finance | Decides what finance needs and writes down exactly how each number is calculated. Doesn't build anything. |
| **Data engineer** | Finance | Turns those requirements into tables, with automated tests and a written "contract" for each one. |
| **Data analyst** | Finance | The independent checker. Recomputes every headline number straight from the raw data, profiles the data before anything is built, and sends precise feedback. Can read everything but change nothing. |
| **Operations manager** | Ops | The financial analyst's counterpart for operations: delivery, lateness, inventory. |
| **Ops data engineer** | Ops | Builds and releases the operations tables. |
| **Platform engineer** | Platform | Looks after the shared foundation every team builds on, handles requests from the other squads, and assembles releases. |

**Why separate the roles?** If the same agent writes the requirement, builds the table and checks it, its own assumptions go unchallenged. Splitting the roles adds a second pair of eyes at each hand-off. The analyst is told explicitly not to trust the engineer's tests, and to re-derive every number independently.

**Why squads?** Squads give clear ownership. When something is wrong with the backlog numbers, there is exactly one squad to talk to, and no one else can quietly "fix" it in a way that breaks something else.

---

## 3. The architecture at a glance

The data flow diagram below shows the whole system: where data comes from, which agent works on it at each step, where results are stored, and how readers get them.

```mermaid
flowchart LR
  %% External entities
  USERS["Finance and ops users<br/>reports, dashboards, demo UI"]

  %% Processes
  P1(["1 · Define requirements<br/>financial analyst · ops manager"])
  P2(["2 · Profile and validate<br/>data analyst"])
  P3(["3 · Build and test<br/>data engineers · platform engineer<br/>dp.py build, owner check"])
  P4(["4 · Promote<br/>owning squad"])
  P5(["5 · Cut release<br/>platform engineer<br/>cross-product tests"])
  P6(["6 · Read<br/>dp.connect_release"])

  %% Data stores
  RAW[("Raw TPC-H database<br/>read-only")]
  DOCS[("Requirements and contracts<br/>Markdown")]
  REQ[("Cross-squad requests<br/>one file per request")]
  FILES[("Versioned product files<br/>one frozen file per version")]
  REG[("Registry<br/>versions, checksums, pins,<br/>current pointers, releases")]
  AUDIT[("Audit log<br/>append-only")]

  USERS -->|business questions| P1
  RAW -->|raw rows| P2
  P2 -->|data profile| P1
  P1 -->|formulas and required tests| DOCS
  DOCS -->|specs| P3
  RAW -->|raw rows| P3
  FILES -->|pinned upstream versions| P3
  P3 -->|change request| REQ
  REQ -->|request to the owning squad| P3
  P3 -->|new version, only if every test passes| FILES
  P3 -->|version entry and pins| REG
  FILES -->|new version to check| P2
  P2 -->|feedback| P3
  P2 -->|sign-off| P4
  P4 -->|move current pointer| REG
  REG -->|current versions and pins| P5
  FILES -->|products to compare| P5
  P5 -->|release snapshot| REG
  REG -->|which file for each product| P6
  FILES -->|read-only data| P6
  P6 -->|consistent numbers| USERS
  P3 & P4 & P5 -.->|who did what| AUDIT
```

*How to read it: rectangles are people outside the system, rounded boxes are steps done by agents, and cylinders are where data is kept. Solid arrows carry data; the dotted arrows are audit entries.*

Three things stand out:

- **Nothing is ever written back over a published file.** Builds only add new files to the versioned store. Promotion and releases only change pointers in the registry, so readers never see a half-built table.
- **The checker reads but never writes.** The data analyst reads raw data and new versions, and its only outputs are feedback and a sign-off.
- **Readers go through the registry.** They ask for the current release and get back exactly the files that were tested together. They never pick files by hand.

---

## 4. How a data product gets made

Here is the order-backlog product (money tied up in orders not yet shipped) as an example:

1. **The request is registered and gets one owning squad.** That owner can't change while the request is open, and a new product can't be built without it.
2. **The financial analyst writes a requirement:** the business question, who will use the answer, the exact formula for each number, and the tests that prove it's right.
3. **The data analyst profiles the raw data**, so the requirement rests on facts rather than guesses: date ranges, gaps, odd distributions.
4. **The data engineer builds the product** in layers. A clean copy of the raw data feeds a shared, conformed core, which feeds the finance-ready tables. The engineer also writes tests and a contract.
5. **The build runs the tests automatically.** If a single test fails, the new version is not published.
6. **The data analyst validates it** by recomputing the numbers from raw data, without relying on the engineer's tests.
7. **The owning squad promotes it**, once a person has approved that exact version for the request. That makes the new version the "current" one.
8. **The platform engineer cuts a release**, once cross-product checks confirm the new version agrees with everything else.

Today all current products pass their own tests (108 in total) and the release passes its 17 cross-product tests. A separate concurrency test suite (71 checks) covers what happens when squads build, promote and read at the same time, when a build crashes halfway, and when a shared upstream changes in a way that breaks the products built on it.

---

## 5. How the design grew

The architecture wasn't designed up front. It grew in three steps, each one forced by a real problem.

**Step 1: one team, one file.** The finance squad built everything into a single database file. That was simple and fine while one team was using it.

**Step 2: a second team arrived.** Operations needed their own tables on top of the same shared core. This exposed the weakness of a single file. DuckDB, the database engine we use, lets only one process write to a file at a time, and nobody can read it while that happens. So one team rebuilding would block the other, and a rebuild of the shared core could change finance's numbers without warning.

So we moved to a **versioned store**:

- Each version of each product is a separate file, and it is made read-only as soon as it is published.
- A rebuild always produces a *new* file with a new version number. Old versions stay readable forever.
- Each version records exactly which versions of its inputs it was built from: its **pins**. A finance table built on core version 1.0.0 keeps using 1.0.0 even after a newer core appears, until the finance squad decides to move.

**Step 3: ownership and releases.** With versions in place, two gaps remained. Nothing stopped one squad from rebuilding another squad's product. And a reader combining products could still mix incompatible versions, such as a finance table on the old core next to an ops table on the new one. So we added:

- **Ownership enforced in code.** Every change has to say which squad is acting, and the tool refuses if that squad doesn't own the product. Every change is written to an audit log.
- **Requests between squads.** If ops needs a new column in the shared core, they write a request file. They don't rebuild core themselves or copy its logic into their own product.
- **Releases.** A release is a snapshot with one version of each product, where every product was built on the same core. Cross-product tests check that the products agree with each other before readers can see the release. The recommended way to read data is "give me the current release", which always returns a consistent picture.

The original single file is still there, read-only, for audit purposes. New work doesn't touch it.

---

## 6. Key decisions and their trade-offs

| Decision | Why | What it costs |
|---|---|---|
| **A shared core, owned by one squad** | One definition of revenue, cost and "open order" for everyone. All products add up to the same totals. | Product squads depend on the platform squad for changes to the core. |
| **Published versions are frozen** | Readers are never blocked or surprised, and a past report can always be reproduced. | Every rebuild uses more disk; a full set of products is about 1 GB. |
| **Pins instead of "always use the latest"** | A change upstream can never silently change your numbers. | Improvements don't spread on their own. Each squad has to rebuild and re-check to adopt a new core. |
| **Tests run inside the build** | A broken version can't be published, even by accident. | Builds are slower, and tests have to be maintained alongside the SQL. |
| **An independent checker** | It catches mistakes the builder can't see in their own work. | It duplicates effort on purpose. |
| **Releases with cross-product tests** | Finance and ops can't disagree about shared facts, such as order counts. | A release waits for the slowest squad to adopt a new core. |
| **Ownership checked by a tool, not a server** | Simple, with no infrastructure, and it works on one machine. Every change is attributed to a squad in the audit log. | A production setup would put a service in front of the store (see section 7). |
| **Everything kept as plain files** (SQL, JSON, Markdown) | Easy for agents and people to read, review and version in git. | Sized for one local disk, which is what the demo needs. |

---

## 7. Taking it beyond the demo

The demo keeps everything on one machine so the ideas are easy to see. The same design extends naturally:

1. **Put a small service in front of the store,** so ownership is enforced centrally when many people and agents share it.
2. **Version the raw data,** or at least checksum it, so a build can prove which input it used.
3. **Run the hand-offs as a service.** The demo already launches a squad from a registered request and pauses for approval, on one machine and one request at a time. A shared version needs a queue, logins and notifications.
4. **Use real data with history** (cost history, stock movements, a real "as-of" date), so the products answer questions the synthetic data can't.
5. **Clean up after crashed builds** automatically, so temporary files from an interrupted build are removed without anyone stepping in.

---

*Further reading: [README](README.md) for setup and commands · [lineage_and_architecture.md](docs/lineage_and_architecture.md) for the technical detail · [versioning_guide.md](docs/versioning_guide.md) for how to read or rebuild a product.*
