# Live readings of 24 December 2026

What the two primary readers answered on the invented hard cases (`../cases`) on 24 December, beside
the readings of 21 December in `../live_readings`. Same prompt; three ways of sending the pages
(`png`, the service's default; `jpeg_85_1600`; `jpeg_85_1600_ultra_high`, which has Gemini only and
pairs with the `jpeg_85_1600` DeepSeek readings). A case with a file for one reader only is a call
that failed. H21 to H24 are not there: the service refuses 640-pixel photos.

Recorded once. Score a change against both sets, with no model call:

    python -m testset.score --kind hard \
      --run-a testset/hard/live_readings_2026-12-24/png/reading_a__gemini__gemini-3.5-flash-lite__re-default \
      --run-b testset/hard/live_readings_2026-12-24/png/reading_b__adaption__deepseek-v4.1-flash-1017__re-none
