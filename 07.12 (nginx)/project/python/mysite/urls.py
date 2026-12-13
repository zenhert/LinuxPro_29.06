from django.contrib import admin
from django.urls import path
from django.http import HttpResponse

def hello_django(request):
    return HttpResponse("Hello from Django server!")

urlpatterns = [
    path('', hello_django),
    path('admin/', admin.site.urls),
]
