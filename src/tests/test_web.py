import asyncio

from poc.web import MOCK_CONFERENCE_PAGE, read_website


def test_every_event_gives_a_start_and_an_end_time() -> None:
    """Task B reads start and end back for approval, so the page must state both."""
    for times in (
        "9:00 AM to 4:00 PM",
        "10:00 AM to 3:00 PM",
        "9:00 AM to 5:00 PM",
        "11:00 AM to 6:00 PM",
    ):
        assert times in MOCK_CONFERENCE_PAGE


def test_the_page_lists_a_finished_event_before_the_upcoming_ones() -> None:
    """The agent has to pick the next one, not read the first line it sees."""
    assert MOCK_CONFERENCE_PAGE.index("Inclusive Web Forum") < MOCK_CONFERENCE_PAGE.index(
        "Screen Reader Summit"
    )
    for event in (
        "Screen Reader Summit",
        "Harbour Accessibility Conference",
        "Assistive Tech Expo",
    ):
        assert event in MOCK_CONFERENCE_PAGE


def test_reading_without_real_websites_returns_the_made_up_page() -> None:
    answer = asyncio.run(read_website("https://example.com", "the next conference", real=False))
    assert answer == MOCK_CONFERENCE_PAGE
