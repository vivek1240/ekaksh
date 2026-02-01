# Ekaksh V3 — 3-Minute Demo Video Script

**Target length:** ~3 minutes (~400–450 words)  
**Pace:** Steady, clear. Pause briefly between sections.

---

## [0:00–0:20] INTRODUCTION — WHAT WE ARE DOING

**[Screen: Title card — “Ekaksh V3 — Document Verification Demo”]**

> "Hi. In this video we are going to **introduce and demonstrate Ekaksh**—our AI-powered document verification system for **property transfer**.
>
> We will cover: **what** Ekaksh is and **what problem** it solves, **how** it works, and then we will **walk through test cases** and run a quick demo so you can see the result in action. Let’s start."

---

## [0:20–0:50] WHAT IT IS & WHY IT MATTERS

**[Screen: Project logo or folder]**

> "**What we are doing** with Ekaksh is this: when someone has a set of property documents—Sale Deed, Aadhaar, PAN, 7/12 extract—we **verify** them automatically. We identify each document type, check that names and property details are consistent across all files, and tell the user whether their pack is ready to submit or what to correct.
>
> Previously, users had to wait **10 to 15 days** to know whether the authority accepted their documents. Acceptance was slow. With **Ekaksh**, they get a **result or recommendation in minutes**—pass, needs correction, or reject—so they can fix issues and resubmit quickly. That **improves acceptance** and reduces the long back-and-forth."

---

#
> The **result is driven by custom rules**: which documents are critical, important, or recommended; what counts as a pass or reject; what issues to flag. As we get more information from the business—authority requirements, new document types, new checks—we apply those rules in the system. So the verification you get in minutes is not generic; it reflects the rules your business and the authority actually use."

---

## [1:45–2:20] TEST CASES WALKTHROUGH

**[Screen: Test_demo folder structure]**

> "We’ll demonstrate this using the **Test_demo** folder, which has success and failure cases.
>
> **TC_success_001** has a complete set: Sale Deed, Aadhaar, PAN, and 7/12 extract, with consistent names and property details. We run the engine on these four files… and we get **PASS** (or high confidence), with documents present, no critical missing, and no major consistency issues.
>
> **TC_success_002** is the same kind of case but with different filenames—TC001_sale_deed, TC001_aadhaar, and so on. Ekaksh doesn’t rely on filenames; it classifies by content. So we still get a **PASS**.
>
> **TC_failure_001** and **TC_failure_002** use documents that are inconsistent or problematic—mismatched names, property details, or quality issues. Here we expect **NEEDS_CORRECTION** or **REJECT**, with clear issues listed in the report.
>
> **TC_failure_003** is the 'missing PAN' case: only Sale Deed, Aadhaar, and 7/12. The report should show **PAN** in *documents_missing_critical* and the decision should reflect that—NEEDS_CORRECTION or REJECT—so users know exactly what to add."

---

## [2:20–2:50] RUNNING THE DEMO (CLI + OPTIONAL UI)

*
- **Optional captions:** Add short captions for "PASS", "REJECT", "Missing: PAN", and "Confidence score" for clarity.

---

## QUICK REFERENCE — CLI COMMANDS FOR RECORDING

**TC_success_001 (PASS):**
```powershell
python ekaksh_engine.py --paths "C:\Users\91626\Downloads\Test_demo\TC_success_001\sale_deed.pdf" "C:\Users\91626\Downloads\Test_demo\TC_success_001\pan.pdf" "C:\Users\91626\Downloads\Test_demo\TC_success_001\aadhaar.pdf" "C:\Users\91626\Downloads\Test_demo\TC_success_001\7_12_extract.pdf" --output result_TC_success_001.json
```

**TC_failure_003 (Missing PAN):**
```powershell
python ekaksh_engine.py --paths "C:\Users\91626\Downloads\Test_demo\TC_failure_003\sale_deed (4).pdf" "C:\Users\91626\Downloads\Test_demo\TC_failure_003\aadhaar (4).pdf" "C:\Users\91626\Downloads\Test_demo\TC_failure_003\7_12_extract (4).pdf" --output result_TC_failure_003.json
```

*(Adjust paths if your Test_demo location differs.)*
