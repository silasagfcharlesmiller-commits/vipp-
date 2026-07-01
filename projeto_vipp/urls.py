# C:\Users\acfov\Desktop\django\projeto_vipp\urls.py
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('expedicao.urls')), # Diz para o Django ler as rotas da expedição
]