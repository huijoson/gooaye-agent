"""Channel-page identity: episodes past the RSS window that still have a video."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

import pytest

from episode_acquirer import (
    EpisodeAcquirer,
    EpisodeNotInOfficialFeedError,
    HttpResponse,
    SourceFormatError,
    SourceMismatchError,
    UrlLibHttpClient,
)
from test_episode_acquirer import (
    ARCHIVE_INDEX_URL,
    CHANNEL_VIDEOS_URL,
    EP232_AUDIO_URL,
    SOUNDON_FEED_URL,
    YOUTUBE_FEED_URL,
    FixtureHttpClient,
    channel_page_response,
    ep232_responses,
    ep691_responses,
    make_repository,
    youtube_feed,
)


EP705_ID = "qlKNIwKglEb"
EP704_ID = "ZCiJlJ7n_E4"
EP704_FILENAME = "EP704_大象.md"
EP704_TRANSCRIPT_URL = "https://whatmkreallysaid.com/episodes/" + quote(EP704_FILENAME)


def oembed_url(video_id: str) -> str:
    return (
        "https://www.youtube.com/oembed?format=json&url="
        + quote(f"https://www.youtube.com/watch?v={video_id}", safe="")
    )


def oembed_response(
    video_id: str,
    title: str = "EP704 | 🐘",
    author: str = "Gooaye 股癌",
) -> HttpResponse:
    return HttpResponse(
        url=oembed_url(video_id),
        status=200,
        content_type="application/json",
        body=json.dumps({"title": title, "author_name": author}).encode(),
    )


def ep704_responses() -> dict[str, HttpResponse]:
    """EP704 is newer than legacy channel.json and outside the RSS window."""
    soundon = """<?xml version="1.0" encoding="UTF-8"?>
<rss xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" version="2.0">
  <channel>
    <title>Gooaye 股癌</title>
    <item>
      <title>EP704 | 🐘</title>
      <link>https://player.soundon.fm/p/954689a5/episodes/ep704</link>
      <pubDate>Sat, 10 Oct 2026 08:00:00 GMT</pubDate>
      <itunes:episode>704</itunes:episode>
      <itunes:duration>00:52:10</itunes:duration>
    </item>
  </channel>
</rss>
""".encode()
    archive = [
        {
            "number": 704,
            "title": "🐘",
            "filename": EP704_FILENAME,
            "display_title": "大象與市場",
            "summary": "市場上的大象與投資判斷。",
            "date": "2026-10-10",
        }
    ]
    return {
        # The RSS window has already moved on to EP720.
        YOUTUBE_FEED_URL: HttpResponse(
            url=YOUTUBE_FEED_URL,
            status=200,
            content_type="application/atom+xml",
            body=youtube_feed(latest_number=720),
        ),
        CHANNEL_VIDEOS_URL: channel_page_response(
            [
                ("n0L3iqDL2jg", "EP720 | 🌰"),
                (EP705_ID, "EP705 | 🎀"),
                (EP704_ID, "EP704 | 🐘"),
                ("abcdefghijk", "EP70 | 不該被當成 EP704"),
            ]
        ),
        oembed_url(EP704_ID): oembed_response(EP704_ID),
        SOUNDON_FEED_URL: HttpResponse(
            url=SOUNDON_FEED_URL,
            status=200,
            content_type="application/rss+xml",
            body=soundon,
        ),
        ARCHIVE_INDEX_URL: HttpResponse(
            url=ARCHIVE_INDEX_URL,
            status=200,
            content_type="application/json",
            body=json.dumps(archive, ensure_ascii=False).encode(),
        ),
        EP704_TRANSCRIPT_URL: HttpResponse(
            url=EP704_TRANSCRIPT_URL,
            status=200,
            content_type="text/markdown",
            body=("# EP704 大象與市場\n\n" + "完整逐字稿內容。" * 200).encode(),
        ),
    }


def test_episode_outside_rss_window_resolves_its_video_from_the_channel_page(
    tmp_path: Path,
) -> None:
    repository = make_repository(tmp_path)
    acquirer = EpisodeAcquirer(
        repository=repository,
        http_client=FixtureHttpClient(ep704_responses()),
        clock=lambda: datetime(2026, 12, 11, 0, 0, tzinfo=UTC),
    )

    result = acquirer.acquire(704)

    assert result.status == "created"
    assert result.youtube_id == EP704_ID
    assert result.audio_url == ""
    assert result.duration_seconds == 3130
    assert result.verification.is_valid

    metadata = repository.get_metadata(704)
    manifest = json.loads(
        (tmp_path / "episode-sources/EP0704/snapshot.json").read_text(encoding="utf-8")
    )
    source_urls = manifest["provenance"]["source_urls"]

    assert metadata.has_video
    assert metadata.youtube_title == "EP704 | 🐘"
    assert metadata.date == "2026-10-10"
    assert source_urls["youtube_metadata"] == CHANNEL_VIDEOS_URL
    assert source_urls["duration_metadata"] == SOUNDON_FEED_URL
    assert "audio_metadata" not in source_urls
    assert "audio_url" not in json.dumps(manifest)


def test_genuinely_video_less_episode_still_uses_podcast_identity(
    tmp_path: Path,
) -> None:
    client = FixtureHttpClient(ep232_responses())
    acquirer = EpisodeAcquirer(repository=make_repository(tmp_path), http_client=client)

    result = acquirer.acquire(232)

    assert result.youtube_id == ""
    assert result.audio_url == EP232_AUDIO_URL
    assert CHANNEL_VIDEOS_URL in client.requested_urls
    assert not any("oembed" in url for url in client.requested_urls)


def test_episode_in_rss_window_does_not_fetch_the_channel_page(tmp_path: Path) -> None:
    client = FixtureHttpClient(ep691_responses())
    EpisodeAcquirer(repository=make_repository(tmp_path), http_client=client).acquire(691)

    assert CHANNEL_VIDEOS_URL not in client.requested_urls


def test_episode_on_neither_channel_page_nor_podcast_feed_is_out_of_window(
    tmp_path: Path,
) -> None:
    acquirer = EpisodeAcquirer(
        repository=make_repository(tmp_path),
        http_client=FixtureHttpClient(ep704_responses()),
    )

    with pytest.raises(EpisodeNotInOfficialFeedError, match="EP703"):
        acquirer.acquire(703)


@pytest.mark.parametrize(
    ("title", "author"),
    [("EP705 | 🎀", "Gooaye 股癌"), ("EP704 | 🐘", "Someone Else")],
)
def test_oembed_that_contradicts_the_channel_page_blocks_the_commit(
    tmp_path: Path, title: str, author: str
) -> None:
    responses = ep704_responses()
    responses[oembed_url(EP704_ID)] = oembed_response(EP704_ID, title, author)
    repository = make_repository(tmp_path)
    acquirer = EpisodeAcquirer(
        repository=repository,
        http_client=FixtureHttpClient(responses),
    )

    with pytest.raises(SourceMismatchError, match="oEmbed"):
        acquirer.acquire(704)
    assert not (tmp_path / "episode-sources/EP0704").exists()


def test_two_videos_claiming_the_same_episode_is_a_mismatch(tmp_path: Path) -> None:
    responses = ep704_responses()
    responses[CHANNEL_VIDEOS_URL] = channel_page_response(
        [(EP704_ID, "EP704 | 🐘"), ("zzzzzzzzzzz", "EP704 | 🐘 重新上傳")]
    )
    acquirer = EpisodeAcquirer(
        repository=make_repository(tmp_path),
        http_client=FixtureHttpClient(responses),
    )

    with pytest.raises(SourceMismatchError, match="several videos"):
        acquirer.acquire(704)


@pytest.mark.parametrize(
    "response",
    [
        HttpResponse(CHANNEL_VIDEOS_URL, 200, "text/html", b"<html>consent</html>"),
        HttpResponse(CHANNEL_VIDEOS_URL, 429, "text/html", b""),
    ],
)
def test_unreadable_channel_page_fails_instead_of_dropping_the_video(
    tmp_path: Path, response: HttpResponse
) -> None:
    responses = ep704_responses()
    responses[CHANNEL_VIDEOS_URL] = response
    acquirer = EpisodeAcquirer(
        repository=make_repository(tmp_path),
        http_client=FixtureHttpClient(responses),
    )

    with pytest.raises(SourceFormatError):
        acquirer.acquire(704)
    assert not (tmp_path / "episode-sources/EP0704").exists()


@pytest.mark.skipif(
    os.environ.get("GOOAYE_LIVE_CONTRACT") != "1",
    reason="set GOOAYE_LIVE_CONTRACT=1 to call public upstream sources",
)
def test_live_ep704_resolves_its_video_from_the_channel_page(tmp_path: Path) -> None:
    repository = make_repository(tmp_path)
    acquirer = EpisodeAcquirer(
        repository=repository,
        http_client=UrlLibHttpClient(timeout_seconds=30),
    )

    result = acquirer.acquire(704)

    assert result.youtube_id == EP704_ID
    assert result.audio_url == ""
    assert result.verification.is_valid
