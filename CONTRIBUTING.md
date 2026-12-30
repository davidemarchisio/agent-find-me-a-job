# Send a change

You can report a fault as an issue, and you can send a change as a pull request. This file says which rights you give with a change. Read it before you send one.

"The owner" is the licensor that the first line of `LICENSE` names. "A change" is each thing that you send for this repo: code, text, data or a picture, in a pull request, in a commit that you push, or as code or text in an issue that you propose for the repo. A report that only describes a fault is no change.

## The rights in your change

By sending a pull request you give the owner the right to use and re-license your change. The same holds for each other way to send a change. In full, when you send a change, you agree to these points:

1. **You may give it.** You made the change yourself, also with the help of an AI tool, or you have the right to give it. When your employer or another person has rights in your work, you have their permission.
2. **Your copyright stays yours.** You can use your own change in any other place.
3. **The rights of the owner.** You give the owner a permanent, worldwide, non-exclusive and free licence for your change. As far as the law permits, it is irrevocable. The licence holds for the change alone and as a part of another work, as source code and in each other form, and for each of these uses:
   - run it and use it, also for a commercial purpose, and also as a service for other people over a network;
   - copy it and store it;
   - change it, translate it and combine it with other works;
   - share and sell your change, rent it out, publish it and put it on the internet;
   - pass these rights on to other people, and license your change under any other terms, also the terms of a paid product and of closed software.
4. **Patents.** You give the owner, and each person who gets the software from the owner, a permanent, irrevocable, worldwide and free licence for each patent claim of yours that your change needs.
5. **The other users.** Each other person gets your change under the licence of this repo.
6. **A signature.** German law asks for a signed paper, or a qualified electronic signature, for the rights in a type of use that nobody knows today (§ 31a UrhG). The owner can ask you for such a signature before a change enters the repo.
7. **No pay and no duty.** The owner owes you no pay for the change, and does not have to use it. You give the change as it is, with no warranty.

You do not agree to a point? Then send no change. You can still open an issue that only describes the fault.

## Work of other people

Copy no code, no text and no data of another person into a change without a word. Name the source, its author and its licence in the pull request. The owner decides whether it can enter the repo. `THIRD-PARTY.md` names each file that is not written for this repo.

## Before you send

- Put no personal value into a change: no name, no address, no CV, no application, no key.
- Turn the hooks on: `python3 scripts/setup_computer.py hooks`. Never bypass a hook.
- Run all tests: `python3 -B scripts/run_tests.py`.
- `docs/developer.md` says how the repo is built.
