import logging
from datetime import datetime

from core.models import LtiPlayState
from lti.services.launch import LTILaunchService

from .exceptions import AGSClaimNotDefined, AGSNoLineItem, AGSNoPlayState
from .oauth import AGSOauth
from .request import AGSRequest
from .score_builder import AGSScoreBuilder
from .services.line_items import AGSLineItemService

logger = logging.getLogger(__name__)


class AGSClient:
    """
    Client for abstracting AGS operations into straightforward instance methods
    Handles acquisition and rotation of access token from the current registration
    Handles user ID acquisition from launch data
    Exposes score builder for Scores service as well as certain Line Items operations
    """

    def __init__(self, play_state=None, *, registration=None):

        if play_state:
            registration = LTILaunchService.get_registration(play_state)
        
        if registration is None:
            raise ValueError("No LTI registration for this play state")

        self.play_state = play_state
        self.registration = registration
        self._oauth = AGSOauth(registration)
        self._access_token = None
        self._user_id = None

    @property
    def access_token(self):
        if not self._access_token:
            self._access_token = self._oauth.get_access_token()
        return self._access_token

    @property
    def user_id(self):
        if self.play_state is None:
            raise AGSNoPlayState()
        self._user_id = self.play_state.ags_user_id
        return self._user_id

    def score_builder(self):
        if self.play_state is None:
            raise AGSNoPlayState()
        return AGSScoreBuilder(self)

    def submit_score(self, score_data):

        if self.play_state is None:
            raise AGSNoPlayState()

        line_item = self.play_state.ags_line_item
        if not line_item:
            raise AGSNoLineItem()

        iso_timestamp = datetime.fromtimestamp(score_data["timestamp"]).isoformat(
            timespec="milliseconds"
        )

        url = f"{line_item}/scores"
        request = AGSRequest(self.access_token)

        body = {
            "userId": self.user_id,
            "activityProgress": score_data["activityProgress"],
            "gradingProgress": score_data["gradingProgress"],
            "timestamp": iso_timestamp,
            "scoreGiven": score_data["scoreGiven"],
            "scoreMaximum": score_data["scoreMaximum"],
            "https://canvas.instructure.com/lti/submission": {
                "new_submission": True,
                "preserve_score": False,
                "submission_type": "basic_lti_launch",
                "submission_data": score_data["submissionUrl"],
            },
        }

        fetch = request.post(url, body)
        return fetch

    def line_items(self, launch_data):
        line_items = AGSLineItemService.get_line_items_from_launch(launch_data)

        request = AGSRequest(self.access_token)

        fetch = request.get(line_items)
        
        return fetch