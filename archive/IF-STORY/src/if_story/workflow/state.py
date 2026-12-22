"""LangGraph 공유 상태 초안. 인증 정보와 영상 원본은 넣지 않는다."""

from typing import Required, TypedDict


class StoryState(TypedDict, total=False):
    event_id: Required[str]
    run_id: Required[str]
    thread_id: Required[str]
    status: Required[str]
    request: dict
    validated: bool
    analysis: dict
    story: str
    storyboard: list[dict]
    version: int
    approval_stage: str
    approval_status: str
    checkpoint_id: str
    approved_version: int
    video_request_id: str
    preview_path: str
    completed_steps: list[str]
    drive_file_ids: list[str]
    notion_page_id: str
    previous_values: dict
    error: str
    retry_counts: dict[str, int]
    compensation: dict
