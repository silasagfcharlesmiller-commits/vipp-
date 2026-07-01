# C:\Users\acfov\Desktop\django\projeto_vipp\wsgi.py
import os
from django.core.wsgi import get_wsgi_application

# Aponta para o seu arquivo de configurações corrigido
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'projeto_vipp.settings')

application = get_wsgi_application()