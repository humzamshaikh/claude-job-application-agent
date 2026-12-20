# Recruiting calendar for students and recent grads

Rough, typical timing in US tech hiring. Every company is different and many hire on a rolling basis, so treat this as a guide to *when to be watching*, not a set of deadlines. The digest flags real deadlines when a posting states one.

| You want | When postings usually appear | Notes |
|---|---|---|
| **Summer internship** (big tech, larger companies) | Late summer through fall of the year before (roughly Aug–Nov) | Many fill on a rolling basis, so applying early matters. Some stay open into winter and spring. |
| **Summer internship** (startups, smaller companies) | Winter through spring (roughly Jan–Apr) | Often posted closer to the start date. HN "Who is hiring?" and YC jobs are good places to look. |
| **Quant / trading internship** | Earliest of all, often early summer of the year before | Expect online assessments soon after you apply. |
| **Off-season internship / co-op** (fall, winter, spring) | About 3–6 months before the term | Check that the posting fits your school's co-op rules and dates. |
| **New-grad full-time** (BS) | Fall of your final year (roughly Aug–Nov), with a second wave in spring | Return offers from internships often come in the fall too. |
| **New-grad full-time** (MS / PhD) | Same as BS for most roles; research roles can be year-round | PhD research roles often go through a researcher or hiring manager directly. |
| **Early career** (graduated 0–2 years ago) | Year-round | Titles vary more: "Software Engineer I", "Associate", "Analyst". |

## Things the digest checks for you

- **Internship terms:** `terms = ["Summer 2027"]` keeps only postings for those terms (postings that list no term are kept).
- **Must return to school:** many internships require you to be enrolled afterward. If you graduate before or during the term, the posting is flagged and ranked down. If it can't tell, it says "check your dates".
- **Term after graduation:** internships that start after you graduate are ranked down.
- **Deadlines:** "Apply by Jan 15", "Applications close 02/01/2027" and similar are read from the posting. Passed deadlines are dropped, and upcoming ones show in the reasons.

## International students (F-1, OPT, STEM OPT, CPT, H-1B)

Set `needs_sponsorship` and `work_authorization` under `[candidate]`. Then:

- Postings that say they can't sponsor, or require US citizenship, ITAR/export-control eligibility or a security clearance, are **excluded** and listed with the reason.
- Postings that offer sponsorship (or mention OPT/STEM OPT/CPT) are **ranked up**.
- Most postings say nothing about sponsorship. Those stay in, so check them yourself or ask the recruiter.

Your answers on application forms should always be truthful. The agent fills sponsorship questions from your profile and never guesses.
