# Open tasks

Delete an item when it is done, and this file when it is empty.

## Stock screener

- [ ] Run the full `make stocks-refresh` and add `make stocks-run` to the nightly schedule
- [ ] Make `/api/stocks/picks` run each preset once (it re-runs every preset per pick; slow with all ~2,600 stocks)
- [ ] Promoter pledge (not on Screener's free page; needs another source)
- [ ] Enable the Screener.in shortlist locally (`SCREENER_ENABLED`, `OWNER_EMAIL`) and check the stock page signed in

## Score

- [ ] Value / quality / growth / momentum / risk score with explanations and confidence

## Portfolio

- [ ] Broker CSV upload (Zerodha / Groww / Upstox) per signed-in user
- [ ] Add / Hold / Trim / Exit per holding, concentration and sector checks, new ideas

## Housekeeping

- [ ] Shrink `frontend/public/demo.mp4` (99.5 MB, close to GitHub's 100 MB limit) or move it to Git LFS
- [ ] Delete the unused `frontend/components/ui/tabs.tsx`
