# Publication Checklist

Status: preparing `yori-growth-log` as a public repo.

## Repo positioning

- [x] Repo name recommendation: `yori-growth-log`
- [x] Public scope: public
- [x] Preserve Mori-family relationship
- [x] Add AI-assisted / co-created disclosure
- [x] License selected: CC BY-NC 4.0 for public text and images
- [ ] Final human review before first push
- [ ] Decide repository description
- [ ] Decide GitHub Pages branch/source

## Content readiness

- [x] Day 0000–Day 0006 entries exported
- [x] Day 0000–Day 0006 images exported
- [x] Broken link check passed
- [x] Sensitive local path / token / MEDIA marker scan passed
- [x] README updated
- [x] About page exists
- [x] Index page exists
- [ ] Human review of public voice
- [ ] Human review of image quality / character consistency

## Autonomy level

Current recommended autonomy:

```text
AI prepares daily draft + image + validation report
Yaze reviews
AI publishes after explicit approval
```

Not yet recommended:

```text
AI generates and publishes directly to public repo without review
```

## Reasons full autopilot is not ready yet

- Visual drift can still happen: hands, brooch, lantern, text labels.
- Public/private boundary still needs human judgement.
- Yori's public voice is still forming.
- Canon changes should be reviewed before being exposed as official.
- Publication incidents are harder to undo once public.

## Graduation criteria for more autonomy

Consider increasing autonomy after:

- [ ] 7–14 consecutive days pass validator and visual QA without major correction
- [ ] Public voice style is stable
- [ ] Reference pack selection is automated
- [ ] Public/private classifier or checklist is reliable
- [ ] GitHub Pages publish flow has rollback instructions
- [ ] Yaze is comfortable with AI committing drafts to a public repo after review

- 首頁的 `<figure class="hero-card"><img src="assets/…">` 與 `<div class="grid">` 是每晚發佈程式的錨點（`scripts/publish_entry.py` 的 `update_index`），改首頁結構要同步改它與 `tests/test_publish_index.py`。
