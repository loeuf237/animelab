import json
from unittest.mock import MagicMock, patch

import pytest

from animelab.services.extractors.base import BaseVideoExtractor, ExtractorResult
from animelab.services.network.http import USER_AGENT, VerificationRequired


class _DummyExtractor(BaseVideoExtractor):
    name = "Dummy"
    domains = ["example.com", "mirror.example.org"]

    async def extract(self, url, referer=None, preferred_quality=None):
        return await super().extract(url, referer=referer, preferred_quality=preferred_quality)


def test_extractor_result_defaults_and_isolation():
    first = ExtractorResult(video_url="https://example.com/a.mp4", server_name="SrvA")
    second = ExtractorResult(video_url="https://example.com/b.mp4", server_name="SrvB")

    assert first.quality == "HD"
    assert first.size == -1
    assert first.qualities == {}
    assert first.qualities_sizes == {}
    assert first.headers == {}
    assert first.subtitles == []
    assert first.audio_tracks == []
    assert first.requirements == []

    first.qualities["720p"] = "https://example.com/720.mp4"
    first.headers["Referer"] = "https://example.com/"
    first.subtitles.append({"lang": "fr", "url": "https://example.com/fr.vtt"})
    first.audio_tracks.append({"lang": "ja", "url": "https://example.com/ja.m4a"})
    first.requirements.append("headers")

    assert second.qualities == {}
    assert second.headers == {}
    assert second.subtitles == []
    assert second.audio_tracks == []
    assert second.requirements == []


def test_extractor_result_to_download_info_populates_quality_when_empty():
    result = ExtractorResult(
        video_url="https://cdn.example/video.mp4",
        server_name="VidServer",
        quality="720p",
        headers={"Referer": "https://embed.example/"},
        size=4096,
        subtitles=[{"lang": "en", "url": "https://cdn.example/en.vtt"}],
        audio_tracks=[{"lang": "ja", "url": "https://cdn.example/ja.aac"}],
        requirements=["referer"],
    )

    info = result.to_download_info()

    assert info == {
        "videoUrl": "https://cdn.example/video.mp4",
        "serverType": "VidServer",
        "selectedQuality": "720p",
        "videoQualities": json.dumps({"720p": "https://cdn.example/video.mp4"}),
        "size": 4096,
        "headers": {"Referer": "https://embed.example/"},
        "subtitles": [{"lang": "en", "url": "https://cdn.example/en.vtt"}],
        "audioTracks": [{"lang": "ja", "url": "https://cdn.example/ja.aac"}],
        "requirements": ["referer"],
    }
    assert result.qualities == {}


def test_extractor_result_to_download_info_empty_quality_falls_back_to_hd():
    result = ExtractorResult(
        video_url="https://cdn.example/video.mp4",
        server_name="VidServer",
        quality="",
    )

    info = result.to_download_info()

    assert info["selectedQuality"] == "HD"
    assert json.loads(info["videoQualities"]) == {"HD": "https://cdn.example/video.mp4"}


def test_extractor_result_to_download_info_merges_or_preserves_qualities():
    merged = ExtractorResult(
        video_url="https://cdn.example/1080.mp4",
        server_name="VidServer",
        quality="1080p",
        qualities={"720p": "https://cdn.example/720.mp4"},
    )
    assert json.loads(merged.to_download_info()["videoQualities"]) == {
        "720p": "https://cdn.example/720.mp4",
        "1080p": "https://cdn.example/1080.mp4",
    }
    assert merged.qualities == {"720p": "https://cdn.example/720.mp4"}

    preserved = ExtractorResult(
        video_url="https://cdn.example/alt.mp4",
        server_name="VidServer",
        quality="1080p",
        qualities={"1080p": "https://cdn.example/original.mp4"},
    )
    assert json.loads(preserved.to_download_info()["videoQualities"]) == {
        "1080p": "https://cdn.example/original.mp4",
    }


def test_extractor_result_to_download_info_without_video_url():
    empty_result = ExtractorResult(video_url="", server_name="VidServer", quality="1080p")
    assert json.loads(empty_result.to_download_info()["videoQualities"]) == {}

    partial_result = ExtractorResult(
        video_url="",
        server_name="VidServer",
        quality="1080p",
        qualities={"720p": "https://cdn.example/720.mp4"},
    )
    assert json.loads(partial_result.to_download_info()["videoQualities"]) == {
        "720p": "https://cdn.example/720.mp4",
    }


def test_base_video_extractor_is_abstract():
    with pytest.raises(TypeError):
        BaseVideoExtractor()


@pytest.mark.asyncio
async def test_base_video_extractor_default_extract_returns_none():
    extractor = _DummyExtractor()
    assert await extractor.extract("https://example.com/embed/1") is None


@pytest.mark.parametrize(
    "url,expected",
    [
        ("", False),
        (None, False),
        ("https://example.com/embed/123", True),
        ("HTTPS://SUB.MIRROR.EXAMPLE.ORG/v/1", True),
        ("https://other-host.net/embed/123", False),
    ],
)
def test_base_video_extractor_matches(url, expected):
    extractor = _DummyExtractor()
    assert extractor.matches(url) is expected


def test_base_video_extractor_matches_empty_domains():
    class NoDomainExtractor(BaseVideoExtractor):
        async def extract(self, url, referer=None, preferred_quality=None):
            return None

    extractor = NoDomainExtractor()
    assert extractor.name == ""
    assert extractor.domains == []
    assert extractor.matches("https://example.com/v") is False


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://stream.example.org/embed/1?a=1#frag", "https://stream.example.org/"),
        ("http://stream.example.org:8080/video.mp4", "http://stream.example.org:8080/"),
        ("", None),
        ("/relative/path", None),
        ("example.com/video", None),
        ("https:///missing-netloc", None),
        ("http://[::1", None),
    ],
)
def test_get_default_referer(url, expected):
    extractor = _DummyExtractor()
    assert extractor.get_default_referer(url) == expected


def test_get_default_referer_reraises_verification_required():
    extractor = _DummyExtractor()
    with patch(
        "animelab.services.extractors.base.urlparse",
        side_effect=VerificationRequired("https://example.com/challenge"),
    ):
        with pytest.raises(VerificationRequired):
            extractor.get_default_referer("https://example.com/embed/1")


def test_get_headers_with_and_without_referer():
    extractor = _DummyExtractor()

    headers_with_ref = extractor.get_headers("https://example.com/embed/123")
    assert headers_with_ref == {
        "User-Agent": USER_AGENT,
        "Referer": "https://example.com/",
    }

    headers_without_ref = extractor.get_headers("/relative/path")
    assert headers_without_ref == {"User-Agent": USER_AGENT}


def test_create_async_client_delegates_to_source_http():
    extractor = _DummyExtractor()
    fake_client = MagicMock()

    with patch("animelab.services.extractors.base.source_http.async_client", return_value=fake_client) as mock_factory:
        client = extractor.create_async_client()
        assert client is fake_client
        mock_factory.assert_called_once_with(headers=None, timeout=10.0, follow_redirects=True)

    with patch("animelab.services.extractors.base.source_http.async_client", return_value=fake_client) as mock_factory:
        custom_headers = {"Referer": "https://example.com/"}
        client = extractor.create_async_client(
            headers=custom_headers,
            timeout=25.0,
            follow_redirects=False,
        )
        assert client is fake_client
        mock_factory.assert_called_once_with(
            headers=custom_headers,
            timeout=25.0,
            follow_redirects=False,
        )
