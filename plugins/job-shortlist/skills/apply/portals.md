# How application sites behave

Field notes from real applications. Sites change, so trust what's on the page over this file.

## Usually no account needed
Ashby, Greenhouse, Lever, Rippling, BambooHR, JazzHR, SmartRecruiters.

## The person needs to sign in
Workday, SuccessFactors, Oracle Cloud (emails a code), UKG, IBM, Apple, Amazon, Y Combinator.

## The person clicks the human check
Y Combinator (hCaptcha), BambooHR and JazzHR (reCAPTCHA). Lever may show one when submitting.

## Quirks
- **Greenhouse:** a dropdown needs a real click before its options can be picked. Phone-code options can be matched by mistake. For the school, type part of the name and pick it.
- **Rippling:** choose Location again from the autocomplete list. Say no to text messages unless `answers.md` says yes.
- **SmartRecruiters:** fields sit inside a shadow DOM, so click by position.
- **JazzHR:** an attached resume may not show as received. Ask the person to check.
- **SuccessFactors:** the resume field appears after opening its tile. It keeps the last resume uploaded.
- **Amazon:** fills in an old resume, so replace it. Press Continue after editing each section.
- **UKG:** its resume reader invents jobs and skills. Delete them. Use the calendar icon for dates.
- **IBM:** type in the dropdown, wait, then press Return. Check the sponsorship answer again.
- **Oracle Cloud:** type the ZIP key by key. Don't use the profile-import field for the resume, because it overwrites the address.

## Browser habits
- Never navigate a tab that holds a filled-in form. Open other pages in a new tab.
- Side panels from browser extensions can shift the page, so look again before clicking by position.
- Before the review stop, scroll through the whole form and compare each answer with `answers.md`.

## Applications by email
Write a draft with the PDF attached and let the person send it.
