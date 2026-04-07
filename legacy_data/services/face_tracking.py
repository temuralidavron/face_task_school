from collections import Counter, deque
from dataclasses import dataclass, field


@dataclass(frozen=True)
class RecognitionVote:
    student_id: int | None
    pinfl: str
    full_name: str
    similarity: float


@dataclass
class FaceTrack:
    track_id: int
    bbox: tuple[int, int, int, int]
    missed_frames: int = 0
    hits: int = 1
    last_recognition_frame: int = -10_000
    votes: deque[RecognitionVote] = field(default_factory=deque)
    stable_vote: RecognitionVote | None = None

    def push_vote(
        self,
        vote: RecognitionVote,
        vote_window: int,
        min_votes: int,
        threshold: float,
    ) -> None:
        self.votes.append(vote)
        while len(self.votes) > vote_window:
            self.votes.popleft()

        known_votes = [item for item in self.votes if item.student_id is not None]
        unknown_votes_count = len(self.votes) - len(known_votes)
        if not known_votes:
            if unknown_votes_count >= min_votes:
                self.stable_vote = None
            self.stable_vote = None
            return

        counts = Counter(item.student_id for item in known_votes)
        winner_id, winner_count = counts.most_common(1)[0]
        winner_votes = [item for item in known_votes if item.student_id == winner_id]
        mean_similarity = sum(item.similarity for item in winner_votes) / len(winner_votes)

        if winner_count < min_votes or mean_similarity < threshold:
            if unknown_votes_count >= min_votes and unknown_votes_count > winner_count:
                self.stable_vote = None
            return

        best_vote = max(winner_votes, key=lambda item: item.similarity)
        self.stable_vote = RecognitionVote(
            student_id=best_vote.student_id,
            pinfl=best_vote.pinfl,
            full_name=best_vote.full_name,
            similarity=mean_similarity,
        )


@dataclass(frozen=True)
class TrackedDetection:
    track: FaceTrack
    face: object


class FaceTrackManager:
    def __init__(
        self,
        max_missed_frames: int = 12,
        iou_threshold: float = 0.25,
        vote_window: int = 12,
        min_votes: int = 3,
        recognition_interval: int = 3,
    ) -> None:
        self.max_missed_frames = max_missed_frames
        self.iou_threshold = iou_threshold
        self.vote_window = vote_window
        self.min_votes = min_votes
        self.recognition_interval = recognition_interval
        self._next_track_id = 1
        self._tracks: dict[int, FaceTrack] = {}

    def update(self, faces) -> list[TrackedDetection]:
        detections = [
            (tuple(int(value) for value in face[:4]), face)
            for face in faces
        ]
        matched_tracks: set[int] = set()
        matched_detections: set[int] = set()
        result: list[TrackedDetection] = []

        candidates: list[tuple[float, int, int]] = []
        for track_id, track in self._tracks.items():
            for detection_index, (bbox, _) in enumerate(detections):
                candidates.append(
                    (bbox_iou(track.bbox, bbox), track_id, detection_index)
                )

        for iou, track_id, detection_index in sorted(candidates, reverse=True):
            if iou < self.iou_threshold:
                break
            if track_id in matched_tracks or detection_index in matched_detections:
                continue

            bbox, face = detections[detection_index]
            track = self._tracks[track_id]
            track.bbox = bbox
            track.missed_frames = 0
            track.hits += 1
            matched_tracks.add(track_id)
            matched_detections.add(detection_index)
            result.append(TrackedDetection(track=track, face=face))

        for detection_index, (bbox, face) in enumerate(detections):
            if detection_index in matched_detections:
                continue

            track = FaceTrack(track_id=self._next_track_id, bbox=bbox)
            self._tracks[self._next_track_id] = track
            self._next_track_id += 1
            result.append(TrackedDetection(track=track, face=face))

        stale_track_ids: list[int] = []
        for track_id, track in self._tracks.items():
            if track_id in matched_tracks:
                continue
            if all(item.track.track_id != track_id for item in result):
                track.missed_frames += 1
            if track.missed_frames > self.max_missed_frames:
                stale_track_ids.append(track_id)

        for track_id in stale_track_ids:
            del self._tracks[track_id]

        return result

    def should_refresh_identity(self, track: FaceTrack, frame_index: int) -> bool:
        if track.stable_vote is None:
            return True
        return (
            frame_index - track.last_recognition_frame
        ) >= self.recognition_interval

    def push_vote(
        self,
        track: FaceTrack,
        vote: RecognitionVote,
        threshold: float,
        frame_index: int,
    ) -> None:
        track.push_vote(
            vote=vote,
            vote_window=self.vote_window,
            min_votes=self.min_votes,
            threshold=threshold,
        )
        track.last_recognition_frame = frame_index


def bbox_iou(
    first: tuple[int, int, int, int],
    second: tuple[int, int, int, int],
) -> float:
    ax1, ay1, aw, ah = first
    bx1, by1, bw, bh = second
    ax2 = ax1 + max(0, aw)
    ay2 = ay1 + max(0, ah)
    bx2 = bx1 + max(0, bw)
    by2 = by1 + max(0, bh)

    inter_x1 = max(ax1, bx1)
    inter_y1 = max(ay1, by1)
    inter_x2 = min(ax2, bx2)
    inter_y2 = min(ay2, by2)
    inter_w = max(0, inter_x2 - inter_x1)
    inter_h = max(0, inter_y2 - inter_y1)
    intersection = inter_w * inter_h

    first_area = max(0, aw) * max(0, ah)
    second_area = max(0, bw) * max(0, bh)
    union = first_area + second_area - intersection
    if union == 0:
        return 0.0
    return intersection / union
