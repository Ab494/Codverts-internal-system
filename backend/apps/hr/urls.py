from rest_framework.routers import SimpleRouter

from .views import PeopleEmployeeViewSet

router = SimpleRouter()
router.register("employees", PeopleEmployeeViewSet, basename="people-employee")

urlpatterns = router.urls
