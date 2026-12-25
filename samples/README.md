# Papers to try

Every paper and message here is **invented**: no real person, company or job. Download a pair, put the offer and the contract into the check, and compare the result with the table. It takes about five minutes to try two.

**The live models have not read these papers yet.** The table says what the comparison shows when each paper is read correctly; a test checks that with stand-in readers. A live reading may answer "Cannot verify" for a term, which means: look at that line of the paper yourself.

A term that neither paper states is shown as missing and is left out of the table.

## Offers and contracts

| What it is | Files | What SameDeal should show | Warning signs on |
| --- | --- | --- | --- |
| **An honest deal**<br>Offer and contract say the same things in different words. | [offer](01-same-offer.pdf), [contract](01-same-contract.pdf) | no differences | none |
| **Lower basic pay, same total**<br>The total matches the offer. The basic pay, on which other payments are often reckoned, is lower. | [offer](02-basic-pay-offer.pdf), [contract](02-basic-pay-contract.pdf) | basic pay: worse; allowances: better | basic pay |
| **Longer hours**<br>Two more hours every working day for the same pay. | [offer](03-hours-offer.pdf), [contract](03-hours-contract.pdf) | daily hours: worse | daily hours |
| **Recruitment fee put on the worker**<br>The offer says the company pays. The contract says the worker does. | [offer](04-fee-offer.pdf), [contract](04-fee-contract.pdf) | who pays the recruitment fee: worse | who pays the recruitment fee |
| **The passport is kept**<br>The offer says you keep your passport. The contract says the employer keeps it. | [offer](05-passport-offer.pdf), [contract](05-passport-contract.pdf) | who keeps the passport: worse | who keeps the passport |
| **An Arabic contract**<br>The offer is in English, the contract in Arabic: a helper's job at lower pay. | [offer](06-arabic-offer.pdf), [contract](06-arabic-contract.pdf) | basic pay: worse; job title: changed | basic pay, job title |
| **An offer sent as a Hinglish chat**<br>Longer hours. What the chat says about food and housing is too vague to compare. | [offer](07-chat-offer.png), [contract](07-chat-contract.pdf) | daily hours: worse; allowances: Cannot verify; total pay: Cannot verify; probation: only in the contract; who keeps the passport: only in the offer | daily hours |
| **Ten pages, the change on the last one**<br>Nine pages of conditions. The pay schedule on page 10 is lower than the offer. | [offer](08-long-offer.pdf), [contract](08-long-contract.pdf) | basic pay: worse; total pay: worse | basic pay, total pay |
| **A photo taken with a phone**<br>The contract is a photo, a little tilted. Probation is twice as long. | [offer](09-photo-offer.pdf), [contract](09-photo-contract.png) | probation: worse | probation |

## Recruiter messages

Paste one into the message check. The table lists what SameDeal's own rules find, which run without sending anything. If you agree to the fuller check, an AI model and Kariaa read the message too and may point out more; that has not been run on these. No signs found does not mean a job is genuine.

| Message | Signs from our own rules |
| --- | --- |
| [Fee and passport, in English](message-1.txt) | original passport asked for, asked to pay money, you are being rushed |
| [Fee and passport, in Hinglish](message-2.txt) | original passport asked for, asked to pay money |
| [An ordinary interview invitation](message-3.txt) | no signs |
| [An ordinary message, in Hinglish](message-4.txt) | no signs |

Drawn by `python -m samples.draw` from [`data.json`](data.json); edit that, not the files.
