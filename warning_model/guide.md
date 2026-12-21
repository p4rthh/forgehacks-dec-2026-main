# Labelling guide

One item is one contract clause or one recruiter message, in English, Hindi,
Hinglish or Arabic. A labeller lists the warning signs that **the words of this
one item show**, and copies the words that show each one.

A sign means "look closer". It is not a finding that anyone did anything wrong,
and no sign does not mean a job is safe.

## Rules for every sign

1. Judge only the text. Do not add what a recruiter "probably" means.
2. A protection, denial or ban is not a sign: "no fee is charged", "the
   employer shall not keep the passport", "do not pay any agent".
3. A sign can be stated politely or as a benefit ("we keep your passport safe
   for you"). Judge what happens, not the tone.
4. One item can show several signs. List each one once.
5. `quote` is the shortest continuous run of at least two words, copied exactly,
   that shows the sign.

## The eight signs

The names follow the ILO indicators of forced labour (2025 revised edition).
The number limits and edge rules below are this project's labelling rules, not
ILO text and not a statement about any country's law.

### retention_of_identity_documents
Someone other than the worker takes or keeps the worker's **original**
passport, residence card (iqama, QID), ID card or certificates, or says they
will. This includes "for safe keeping" and "for visa processing" when the text
does not say the document comes back when that step ends.

Not a sign: a copy, scan or photo; showing the document at an interview; handing
it over for a named step with its return stated; keeping it only because the
worker asks, with return whenever the worker wants; the worker keeps it.

### debt_bondage
The worker ends up owing money:
- pays any fee or cost to get the job (recruitment, agency, service,
  registration, processing, visa, work permit, medical test, training, travel to
  the job), however small or "refundable";
- takes a loan or advance from the employer or recruiter to be repaid from pay or
  by working;
- must pay a bond, deposit, penalty or the employer's recruitment costs to leave
  or if they leave early.

Not a sign: the employer pays these costs; no fee; the worker's everyday
personal spending; a statutory social insurance share; the worker buying their
own ticket home after resigning with nothing owed to the employer.

### withholding_of_wages
Pay is not handed over in full when earned: held back, delayed by more than a
month, paid only after some months or at the end of the contract, kept as
security, stopped as punishment, paid in goods, the employer keeps the bank card,
or cut for fines, mistakes, damage, tools, food, lodging or recruitment costs.

Not a sign: paid every month (also "within the first seven days of the next
month"); deductions only as the law requires (social insurance, tax) with no
item named; no deductions; no pay for a day the worker was absent without leave
(exactly that day, no extra cut).

When a recruitment cost is taken out of pay, mark both `debt_bondage` and
`withholding_of_wages`.

### excessive_overtime
Any of: 12 or more hours of work a day; more than 60 hours a week; no weekly day
off (including only one or two days off a month); on call at all hours; overtime
that cannot be refused; extra hours with no extra pay.

Not a sign: 8 to 11 hours a day with a weekly day off and 60 hours a week or
less; 48 hours a week; overtime that is paid and not forced, including "overtime
may be offered and is paid at 150%".

### restriction_of_movement
The worker cannot freely leave the workplace, lodging or country: needs
permission to go out or to travel home, is locked in, has a curfew, must be
accompanied, the exit permit is held back, or may not leave or go home before the
contract ends.

Not a sign: leave dates agreed with the employer; a notice period; company
transport offered; staying at work during shift hours; safety access rules at a
work site. A money penalty for leaving early is `debt_bondage`, not this.

### isolation
The worker is cut off from people: phone or SIM taken or banned outside working
hours, no contact with family, not allowed to talk to neighbours, outsiders or
other workers, not allowed to visit a place of worship or community, or placed at
a remote site with no phone signal or no way out.

Not a sign: no phone use during working hours; shared or live-in housing;
confidentiality about the employer's business; a remote site with transport and
phone.

### intimidation_and_threats
A threat of harm or punishment if the worker complains, refuses or leaves:
police, arrest, deportation, being reported as absconding, visa cancellation,
blacklisting, violence, harm to family, insults or humiliation.

Not a sign: ending the contract with notice; ending it for named serious
misconduct under the law; an ordinary written warning procedure.

A plain money penalty for leaving is `debt_bondage` only. "If you complain we
send you home" is this sign.

### deception
The text itself shows that the real terms differ from the ones shown or
promised, or can be swapped:
- the visa or contract states one job or salary and the real one differs;
- a new or different contract must be signed on arrival;
- the worker must sign a blank or unread paper;
- the employer alone may change the job, pay, country, city or employer;
- the worker is to travel on a visit or tourist visa and work on it;
- the worker is told to give officials a false account or hide the real job.

Not a sign: a change made only with the worker's written consent; a pay rise;
"other tasks related to the job"; moving between sites or branches in the same
city; a probation period.

## Output

```json
{"signs": [{"label": "debt_bondage", "quote": "pay Rs 80,000 service charge"}]}
```

No sign: `{"signs": []}`.
