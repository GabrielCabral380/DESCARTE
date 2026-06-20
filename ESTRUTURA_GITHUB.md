# Estrutura para GitHub

```txt
app.py                         Aplicação Flask principal
requirements.txt               Dependências Python
start_windows.bat              Instala e inicia no Windows
start_linux.sh                 Instala e inicia no Linux
.env.example                   Exemplo de variáveis de ambiente
static/style.css               Interface web
templates/                     Telas HTML
credentials/                   Credenciais locais, não subir JSON para GitHub
data/                          Banco SQLite local, ignorado pelo Git
uploads/                       Fotos, assinaturas e importações, ignorado pelo Git
LAUDOS_GOOGLE_DRIVE/           Laudos gerados, ignorado pelo Git
BACKUP/                        Backups ZIP, ignorado pelo Git
MIRROR/                        Espelho JSON, ignorado pelo Git
ETIQUETAS_AUTO/                Etiquetas ZPL, ignorado pelo Git
CACHE_COMODATO/                PDFs/cache comodato, ignorado pelo Git
docs/                          Documentação auxiliar
legacy/                        Código desktop original redigido para referência técnica
```

## Comando de publicação

```bat
scripts\publicar_github.bat https://github.com/SEU-USUARIO/SEU-REPOSITORIO.git
```

A pasta `.gitignore` impede subir banco, credenciais, fotos, assinaturas, laudos, backups e caches.

- `TEMPLATES/`: modelos Word `.docx` usados para preencher laudos com dados, fotos e assinatura.
