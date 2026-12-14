---
status: accepted
date: 2026-12-14
---

# Channel page identity for episodes beyond the RSS window

ADR 0007 resolved identity as YouTube RSS, then legacy channel metadata, then the official podcast feed, and treated reaching the last tier as proof that an episode has no public video. That inference is wrong for a whole band of episodes: the RSS feed lists only the latest 15 uploads and legacy `channel.json` stops around EP690, so any episode newer than the legacy metadata that has already rolled out of the feed reached the podcast tier while its video was still public. EP704–EP706 were committed as Video-less Episodes this way on 2026-12-11 and had to be repaired by hand.

Identity now resolves in four tiers: YouTube RSS, legacy channel metadata, the official channel videos page (`https://www.youtube.com/@Gooaye/videos`), and only then the podcast feed. The channel page is read from its embedded `ytInitialData`: each upload is a `lockupViewModel` whose `contentId` is the video ID and whose title is `metadata.lockupMetadataViewModel.title.content`; the match is the lockup whose title begins with `EP{N}` not followed by another digit. A match is confirmed through YouTube oEmbed, whose `title` must name the same episode and whose `author_name` must be `Gooaye 股癌`. The page has no publication date or duration, so both still come from the SoundOn feed, and the snapshot records the channel page as `youtube_metadata` and SoundOn as `duration_metadata`, the same provenance the manual repair wrote.

The podcast tier, and with it a Video-less Episode, is reached only when the channel page loads, parses, and does not list the episode. An unreadable page (an HTTP error, a consent interstitial without `ytInitialData`), two videos claiming one episode, or an oEmbed that disagrees fails the acquisition rather than falling through, because falling through is exactly the silent mislabelling this ADR exists to prevent. The page's initial data covers only the most recent uploads (about 30), which is enough to bridge the feed window and legacy metadata in normal operation; older episodes such as EP232 are not listed there and keep the ADR 0007 behaviour.
