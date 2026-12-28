# Design note: a data team made of AI agents

*How the platform is put together, why it looks the way it does, and where it falls short.*

---

## In one minute

- We built a small data platform where **the team members are AI agents**. Each one has a single job: define what finance or operations needs, build the tables, or check the numbers.
- The agents work in **three squads**: platform, finance and ops. Each squad **owns** its data products. Only the owner can change them, and everyone else has to ask.
- Every version of every product is **frozen once published**. Nobody edits a published table; a fix becomes a new version. That means a report someone ran last week still gives the same numbers today.
- A **release** bundles one version of every product that is known to fit together. It is checked by tests that compare products against each other, so finance and ops can't quietly disagree about how many orders exist.
- Checks are built in at every step, and they paid off. The analyst agent caught that **95% of the apparent order backlog was an artifact** of how the test data was generated, along with several smaller mistakes, before any of them reached a dashboard.

The data is the public TPC-H benchmark dataset: synthetic sales data for a wholesale supplier.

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

## 3. How a data product gets made

Here is the order-backlog product (money tied up in orders not yet shipped) as an example:

1. **The financial analyst writes a requirement:** the business question, who will use the answer, the exact formula for each number, and the tests that prove it's right.
2. **The data analyst profiles the raw data**, so the requirement rests on facts rather than guesses: date ranges, gaps, odd distributions.
3. **The data engineer builds the product** in layers. A clean copy of the raw data feeds a shared, conformed core, which feeds the finance-ready tables. The engineer also writes tests and a contract.
4. **The build runs the tests automatically.** If a single test fails, the new version is not published.
5. **The data analyst validates it** by recomputing the numbers from raw data, without relying on the engineer's tests.
6. **The owning squad promotes it**, which makes the new version the "current" one.
7. **The platform engineer cuts a release**, once cross-product checks confirm the new version agrees with everything else.

Step 5 is where the backlog story got interesting. The first version reported about **109 billion** in open orders. The analyst noticed that almost all of it, about **104 billion**, came from orders dated *after* the point where the generator stops shipping orders. That's an artifact of how TPC-H fakes its data, not real backlog. The genuine figure is about **5.5 billion**. The product was rebuilt so that both numbers appear side by side, clearly labelled, and you can't quote one without the other.

---

## 4. How the design grew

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

## 5. Key decisions and their trade-offs

| Decision | Why | What it costs |
|---|---|---|
| **A shared core, owned by one squad** | One definition of revenue, cost and "open order" for everyone. All products add up to the same total (218.10 bn net revenue). | Product squads depend on the platform squad for changes to the core. |
| **Published versions are frozen** | Readers are never blocked or surprised, and a past report can always be reproduced. | Every rebuild uses more disk; a full set of products is about 1 GB. |
| **Pins instead of "always use the latest"** | A change upstream can never silently change your numbers. | Improvements don't spread on their own. Each squad has to rebuild and re-check to adopt a new core. |
| **Tests run inside the build** | A broken version can't be published, even by accident. | Builds are slower, and tests have to be maintained alongside the SQL. |
| **An independent checker** | It catches mistakes the builder can't see in their own work (see section 6). | It duplicates effort on purpose. |
| **Releases with cross-product tests** | Finance and ops can't disagree about shared facts, such as order counts. | A release waits for the slowest squad to adopt a new core. |
| **Ownership checked by a tool, not a server** | Simple, with no infrastructure, and it works on one machine. | It records accountability rather than enforcing security (see section 7). |
| **Everything kept as plain files** (SQL, JSON, Markdown) | Easy for agents and people to read, review and version in git. | The registry assumes one local disk; it isn't built for a shared network drive. |

---

## 6. What the checks caught

These came from the analyst's validation rounds and are recorded in `data_products/analysis/validation.md`.

- **Backlog inflated about 20 times** by test-data artifacts (section 3). It was the most serious finding, and the product was redesigned around it.
- **A misleading "top 10% of customers" figure.** The first version ranked all 150,000 customers, including 50,004 who never ordered anything, which gave 26.2%. Among customers who actually ordered, the top 10% hold 18.4%. Both are now shown, with the second labelled as the one to quote.
- **A wrong label in a contract.** The overstock share was described as "67.9% of part-supplier pairs". The analyst found it is 67.3% of pairs; 67.9% is the share of inventory *value*. The text was corrected.
- **Tiny differences after migration.** Moving to the versioned store changed some concentration figures in the 17th decimal place. The analyst confirmed this was floating-point rounding, with neither version wrong, and added a rule: compare such numbers with a tolerance, never with exact equality.
- **Numbers that look like insights but aren't.** The 64.9% gross margin, the identical performance of every shipping mode, and the supplier "on-time ranking" are all products of synthetic data. The supplier spread is the same size as random noise. The docs and dashboards say so next to each number.

Today all current products pass their own tests (108 in total) and the release passes its 17 cross-product tests. A separate concurrency test suite (51 checks) covers what happens when squads build, promote and read at the same time, when a build crashes halfway, and when a shared upstream changes in a way that breaks the products built on it.

---

## 7. Honest limits

- **Ownership is a record, not a lock.** Anyone with access to the machine can claim to be any squad or edit files directly. The audit log and checksum verification detect tampering afterwards; they don't prevent it. Real enforcement would need separate user accounts or a server in front of the data.
- **The raw database isn't versioned.** It's assumed never to change. We record its size and timestamp, but not a checksum.
- **Nothing schedules the work.** The agents act when asked, and a person (or the main Claude Code session) coordinates who does what next. There is no automatic pipeline that reacts to new data.
- **Downstream rebuilds are manual by design.** That's safe, but it means adopting a new core takes a coordinated round of rebuilds across squads.
- **A crashed build leaves clutter.** If a build is killed halfway, nothing is published and the version number can be built again, but its temporary file stays on disk until someone deletes it. One edge case is still untested: someone deleting or renaming a published file by hand.
- **It's a single-machine design.** The registry relies on file locking on a local disk.
- **The data is synthetic.** The platform's guarantees are real, but the business conclusions aren't. None of the figures should be read as real performance.

---

## 8. If we took this further

1. **Put a small service in front of the store,** so ownership is actually enforced rather than just recorded.
2. **Version the raw data,** or at least checksum it, so a build can prove which input it used.
3. **Automate the hand-offs:** a new requirement opens a task for the engineer, a published version triggers the analyst's validation, and passing validation proposes a promotion.
4. **Use real data with history** (cost history, stock movements, a real "as-of" date), so the products answer questions the synthetic data can't.
5. **Clean up after crashed builds** automatically, and test deleting or renaming a published file by hand.

---

*Further reading: [README](README.md) for setup and commands · [lineage_and_architecture.md](docs/lineage_and_architecture.md) for the technical detail · [versioning_guide.md](docs/versioning_guide.md) for how to read or rebuild a product · [data_quality_and_limitations.md](docs/data_quality_and_limitations.md) for every caveat.*
