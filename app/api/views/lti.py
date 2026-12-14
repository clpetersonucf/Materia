import logging

from api.serializers import LtiSerializer, WidgetInstanceSerializer
from api.views.embedded import EmbeddedView

# from api.serializers import LtiSerializer, WidgetInstanceSerializer
from core.message_exception import MsgFailure, MsgNoPerm, MsgNotFound
from core.models import WidgetInstance
from lti.ags.client import AGSClient
from lti.services.auth import LTIAuthService
from lti_tool.models import LtiDeployment
from rest_framework.response import Response

logger = logging.getLogger(__name__)


class LtiWidgetInstancesInCourseView(EmbeddedView):
    def get(self, request):

        grant = request.auth
        if (
            grant.purpose != "course-navigation"
            or not LTIAuthService.is_user_course_author(grant.launch_data)
        ):
            raise MsgNoPerm()

        context_id = grant.context_id

        if not context_id:
            raise MsgNotFound(msg="No context ID provided")

        deployment = LtiDeployment.objects.select_related("registration").get(
            pk=grant.deployment_id
        )

        if grant.launch_data is None:
            raise MsgNotFound(msg="Could not recover launch data")

        try:
            ags = AGSClient(registration=deployment.registration)
            # grab line items for the given course context
            line_items = ags.line_items(grant.launch_data)
        except Exception:
            raise MsgFailure(msg="Could not retrieve course line items")

        if not isinstance(line_items, list):
            raise MsgFailure(msg="Could not retrieve course line items")

        # create a dict of resource link ids from the list of line items
        resource_link_ids = {
            item["resourceLinkId"]: item.get("label")
            for item in line_items
            if item.get("resourceLinkId")
        }

        # get instance list via the LTI model relation
        instances = WidgetInstance.objects.filter(
            lti_embeds__context_id=context_id,
            lti_embeds__resource_link__in=resource_link_ids,
        ).distinct()

        data = []

        for instance in instances:
            # there are potentially multiple lti embeds per instance.
            # resolve if we should only return instances or embeds too
            embeds = getattr(instance, "lti_embeds").filter(
                context_id=context_id, resource_link__in=resource_link_ids.keys()
            )
            item = WidgetInstanceSerializer(instance).data
            item["lti_data"] = [
                {
                    **LtiSerializer(embed).data,
                    "lti_resource_name": resource_link_ids[embed.resource_link],
                }
                for embed in embeds
            ]
            data.append(item)

        return Response(data)
