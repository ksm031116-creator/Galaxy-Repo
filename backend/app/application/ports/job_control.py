"""작업 처리기가 작업 줄의 상태를 스스로 적었음을 알리는 신호.

AI 줄의 실패는 §6.4대로 "미루기(waiting_quota, 횟수에 세지 않음)"나 "한 번 더"가 있어서,
줄 처리기의 complete/fail 둘로는 나타낼 수 없다. 처리기가 작업 줄을 직접 적은 뒤 이 예외를 올리면
줄 처리기는 complete도 fail도 부르지 않는다.
"""


class JobStateRecorded(Exception):
    def __init__(self, outcome: str) -> None:
        super().__init__(outcome)
        self.outcome = outcome
