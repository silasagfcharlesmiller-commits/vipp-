# C:\Users\acfov\Desktop\django\expedicao\urls.py
from django.urls import path
from . import views

urlpatterns = [
    path('', views.painel_expedicao, name='painel_expedicao'),
    path('bipar-chave-danfe/', views.bipar_chave_danfe, name='bipar_chave_danfe'),
    path('atualizar-status-fila/', views.atualizar_status_fila, name='atualizar_status_fila'),
    path('api-consultar-cep/', views.api_consultar_cep, name='api_consultar_cep'),
    path('api-buscar-endereco/', views.api_buscar_endereco, name='api_buscar_endereco'),
    path('configuracoes/', views.configuracoes, name='configuracoes'),
    
    # 🎯 NOVA ROTA DA EXPEDIÇÃO DO VIPP
    path('transmitir-vipp-ftp/', views.transmitir_vipp_ftp, name='transmitir_vipp_ftp'),
    path('remover-nota/', views.remover_nota, name='remover_nota'),
]