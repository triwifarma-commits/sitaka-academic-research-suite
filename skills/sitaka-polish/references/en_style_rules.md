# Sitaka Polish — Universal Patterns (EN + ID), English Delta & Audit Mode

Reference catalog for `/sitaka-polish`. Apply **Section 1** to every English or Indonesian manuscript, **Section 2** to English sections only, and **Section 4** when auditing drafts edited by another LLM.

---

## 1. Layer 1: Universal AI-Slop Patterns (`U1`–`U24`)

### A. Content & Significance Inflation
- **U1. Significance & legacy inflation:** Replace grand claims (`pivotal`, `testament`, `evolving landscape`, `indelible mark` / `tonggak penting`, `bukti nyata`, `peran krusial`, `lanskap yang terus berkembang`) with concrete functions, dates, or evidence.
- **U2. Context-free notability name-dropping:** Replace media lists (`featured in NYT, BBC...`) with one concrete source, year, and claim.
- **U3. Tacked-on participle analysis (`-ing` / `-kan` / `-i`):** Cut superficial sentence tails (`..., highlighting / underscoring / reflecting / fostering...` / `..., menyoroti / menekankan / mencerminkan...`) or rewrite into grounded sentences with concrete actors.
- **U4. Promotional / brochure language:** Replace `nestled`, `vibrant`, `breathtaking`, `groundbreaking`, `boasts` / `semarak`, `memukau`, `revolusioner` with neutral, measurable descriptors.
- **U5. Vague attribution (weasel words, ID `B5`):** Replace `Experts say`, `Observers note` / `Para ahli berpendapat`, `Banyak peneliti sepakat` with the actual verified source or flag for author confirmation.
- **U6. Formulaic "Challenges & Future Prospects" wraps:** Replace `Despite these challenges... continues to thrive` with concrete facts, dates, and documented actions.

### B. Diction, Fillers & Hedging
- **U7. AI prestige buzzwords (ID `B3`):** Replace `delve`, `tapestry`, `interplay`, `intricate`, `enhance`, `foster`, `garner`, `showcase`, `underscore` / `menggali`, `permadani`, `keterkaitan intrinsik`, `holistik`, `transformatif`, `tak terbantahkan` with plain, exact verbs and nouns.
- **U8. Bureaucratic filler phrases (ID `B1`, `B2`):** Tighten `In order to` -> `To`, `Due to the fact that` -> `Because`, `It is important to note that` -> cut; ID: `Dalam rangka mencapai` -> `Untuk mencapai`, `Dikarenakan fakta bahwa` -> `Karena`, `Penting dicatat bahwa` -> cut.
- **U9. Stacked hedging & modality (ID `B4`):** Collapse `could potentially possibly be argued` / `bisa jadi mungkin berpotensi dapat` to one precise qualifier (`may` / `dapat` / `kemungkinan`).
- **U10. Ceremonial authority openers:** Cut `At its core`, `What really matters`, `Fundamentally` / `Pada intinya`, `Pada hakikatnya`; state the claim directly.

### C. Rhythm, Rhetoric & Structure
- **U11. Mechanical Rule of Three / Triplets (ID `D3`):** Break gratuitous three-item lists (`efficiency, reliability, and longevity`) and four-item uniform-prefix runs by cutting redundancy, showing hierarchy, or splitting distinct relations.
- **U12. Negative parallelism & anticipatory negation (ID `D7`):** Rewrite `Not only X, but also Y`, `It's not just X, it's Y` / `Bukan sekadar X, melainkan Y`, `bukan berarti` into direct affirmative statements (preserve statistical *"tidak berarti"*).
- **U13. Excessive synonym cycling:** Repeat the clearest technical term or use a clean pronoun instead of cycling 4 synonyms for the same entity.
- **U14. False ranges (ID `D12`):** Replace non-scalar `from X to Y` / `mulai dari X hingga Y` with a direct enumeration.
- **U15. Uniform cadence, staccato runs & punchline kickers (ID `A4`):** Vary sentence lengths organically; close paragraphs with concrete data or limitations carrying **new** information, never slogans or aphorisms.
- **U16. Signposting announcements (ID `D1`, `D8`):** Cut `Let's dive in`, `Here's what you need to know` / `Mari kita lihat`, `Dalam era perkembangan...`; merge topic intros with the first factual detail.
- **U17. Forced metaphors & anthropomorphism:** Replace personification of models/equations (`the model is timid/bold`, `the equation knows`) with literal measurable behavior (established dead technical metaphors like *vanishing gradient* are fine).
- **U18. Self-answered rhetorical questions & monotonous openers:** Replace repeated `What makes X good? Y.` or habitual `Interestingly,`, `Crucially,` / `Pertanyaannya sederhana.`, `Perhatikan bahwa.` with direct prose.
- **U19. Generic optimistic closers (ID `D2`):** Cut `The future looks bright` / `Masa depan terlihat cerah`; end on the last concrete finding or planned step.

### D. Formatting & Chatbot Artifacts
- **U20. Excess em dashes (`—`) & prose en dashes (`–`):** Replace prose dashes with commas, periods, colons, or parentheses (keep numeric range en dashes in bibliographies/tables and hyphens `-` in reduplicated words).
- **U21. Mechanical bolding, inline-header bullet dumps & decorative emojis (ID `D6`, `D11`):** Remove bolding on routine terms, convert `- **Aspect:** ...` dumps to prose where natural, and strip decorative emojis.
- **U22. Conversational chatbot residue (ID `D11`):** Strip `Great question!`, `Here is...`, `I hope this helps!`, `Let me know if...` and Indonesian equivalents.
- **U23. Knowledge-cutoff disclaimers:** Strip `as of [date]`, `based on available information`, `while specific details are limited...`.
- **U24. Sycophancy & reassurance kickers:** Strip `You're absolutely right!`, `That's an excellent point`, `And that's okay`.

---

## 2. Layer 2: English-Only Delta (`EN-1`–`EN-6`)

- **EN-1. Copula avoidance:** Replace inflated copulas (`serves as`, `stands as`, `marks`, `represents`, `boasts`, `features`) with direct `is`, `are`, or `has`.
- **EN-2. Over-hyphenated everyday pairs:** Avoid mechanical hyphenation (`cross-functional`, `high-quality`, `data-driven`, `real-time`, `end-to-end`) unless functioning as true compound modifiers before a noun.
- **EN-3. Heading case:** Prefer sentence case unless target journal guidelines mandate Title Case.
- **EN-4. Quote consistency:** Normalize curly quotes to straight quotes unless the target manuscript consistently uses typographic quotes.
- **EN-5. Actorless fragments:** Restore clear subjects when agentless fragments obscure responsibility or causal flow.
- **EN-6. Blog/corporate clichés:** Strip `at the end of the day`, `when it comes to`, `deep dive`, `game-changer`, `double down`, `navigate challenges`, `lean into`, `unpack`.

---

## 3. Voice Calibration & Preserving Human Signals

- **Essays & reflective prose:** Vary sentence rhythm, acknowledge complexity or tension candidly, and retain authentic author stance.
- **Academic, technical & legal prose:** Calm, exact neutrality *is* the authentic scholarly voice — never inject casual opinions or first-person filler.
- **Preserve authentic human markers:** Unrounded specifics, exact dates/IDs, honest limitations, wide sentence-length variance, and domain precision.

---

## 4. LLM-Edit Audit Mode (11 Mandatory Preservation Checks)

When auditing a manuscript edited by another LLM against an original version:
1. **Code blocks:** Exact character-for-character and indentation match.
2. **Numbers:** Normalize decimal separators and diff numeric sets; missing numbers signal silently deleted sentences.
3. **Cross-references:** Verify counts of `Equation`, `Table`, `Figure`, `Program` (and ID equivalents) plus year citations never drop.
4. **Paragraph counts per section:** Detect silently merged or dropped paragraphs.
5. **Cited sentences:** Confirm every cited claim still matches the original finding without distortion.
6. **New terminology:** Check cross-chapter consistency with sibling documents.
7. **Section headings:** Flag any heading rename (affects TOC and cross-references) for author approval.
8. **Display equations:** Confirm `$$` / `\begin{equation}` blocks were not split or altered without permission.
9. **Units & percent notation:** Preserve consistent `%` vs. *percent/persen* (ignore figure width attributes).
10. **List syntax:** Ensure blank lines precede numbered lists and nested items so numbering never resets.
11. **Density balance:** Compare natural discourse markers and hedging words to catch over-compression.
