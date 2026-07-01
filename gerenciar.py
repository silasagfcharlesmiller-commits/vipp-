# C:\Users\acfov\Desktop\django\gerenciar.py
import os
import sys

def main():
    """Inicializador do Servidor Django."""
    # O nome antes de '.settings' TEM que ser exatamente o nome da sua pasta de configuração
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'projeto_vipp.settings')
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Não foi possível importar o Django. Verifique se ele está instalado."
        ) from exc
    execute_from_command_line(sys.argv)

if __name__ == '__main__':
    main()