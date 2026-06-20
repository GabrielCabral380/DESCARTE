# Funcionalidades convertidas do código original

Base analisada: `descarte web(1).txt`, que contém a versão desktop Tkinter 5.5 Enterprise do sistema de descarte.

## Mapeamento principal

| Módulo original | Conversão web |
|---|---|
| Cadastro de equipamento | `/equipamentos/novo` |
| Consulta/listagem/filtros | `/equipamentos` |
| Edição e exclusão lógica | `/equipamentos/<id>/editar` e exclusão lógica |
| Fotos | Upload múltiplo em equipamento e estoque |
| Avaliação técnica padrão por tipo | Tipos/avaliações em `/configuracoes/tipos` |
| Locais de descarte | cadastro direto em `/equipamentos/novo` e gestão em `/configuracoes/locais` |
| Técnicos/permissões | `/usuarios`; Gabriel pode cadastrar sem assinatura, demais fluxos exigem assinatura |
| Usuário Gabriel especial | protegido por código, não editável/desativável; único dono do sistema |
| Relatórios PDF | `/relatorios` |
| Relatórios Excel | `/relatorios` |
| Relatórios CSV | `/relatorios` |
| Relatório Word | `/relatorios` |
| BIP | exportação BIP CSV |
| Laudo individual | `/laudos/<equipamento>/gerar` gera DOCX + PDF e entrega pacote ZIP |
| Laudos em lote | relatório `batch_laudos` gera ZIP com Word + PDF de cada equipamento |
| Anti-duplicidade de laudos | tabela `generated_laudos` com UNIQUE por equipamento, arquivo e hash |
| Pasta Google Drive de laudos | pasta local `LAUDOS_GOOGLE_DRIVE` + upload Drive opcional |
| Estoque | `/estoque` |
| Cadastro de item de estoque | `/estoque/novo` |
| Entrada/saída/ajuste | `/estoque/<id>/movimento` |
| Saídas do estoque | `/estoque/saidas` |
| Etiqueta Zebra equipamento | `/etiquetas/equipamento/<id>` |
| Etiqueta Zebra estoque | `/etiquetas/estoque/<id>` |
| Impressão TCP/IP Zebra | configuração de IP/porta + envio opcional |
| Backup ZIP | `/backup/criar` |
| Validação de backup | `/backup/validar` |
| Importação/merge ZIP | `/backup/importar` |
| Proteção path traversal | `safe_extract_zip` |
| Rollback pré-merge | cópia pré-merge do SQLite |
| Espelho | `MIRROR/mirror_latest.json` |
| Auditoria | `/auditoria` e `/auditoria.csv` |
| Verificação de integridade | `/sistema/verificacao` |
| Reparo do sistema | `/sistema/reparar` |
| Importação DOCX | `/importar-docx` importa laudos existentes e extrai campos/imagens |
| Template Word de laudo | `/modelos-laudo` importa/seleciona modelo .docx e preenche placeholders |
| Extração de imagens DOCX | `extract_images_from_docx` |
| Garantia Dell/Lenovo/manual | `/garantia/<id>` |
| Comodato/SharePoint cache | `/comodato` |
| Pesquisa por CPF/RG/patrimônio/serial/chamado | `/comodato` |

## Observações técnicas

- A interface Tkinter foi substituída por Flask/Jinja.
- As funções Windows específicas que dependiam de GUI, Playwright empacotado ou `win32print` foram convertidas para fluxo web equivalente, com foco em arquivo ZPL e impressão TCP/IP.
- O módulo de garantia foi mantido como registro/cache de evidência, pois consultas reais de portais Dell/Lenovo podem exigir sessão, autenticação ou mudança de página.
- A integração SharePoint/Comodato foi convertida para cache por upload de PDFs e pesquisa local. O campo de URL SharePoint permanece nas configurações para evolução futura.
- A pasta Google Drive informada é tratada como destino obrigatório dos laudos via pasta local sincronizável e API opcional.

## Correções solicitadas nesta versão

- O campo **Local** no cadastro de equipamento permite informar um novo local de descarte e cadastrá-lo automaticamente.
- Somente o usuário **Gabriel** pode remover ou desativar locais de descarte.
- Qualquer conta legada chamada `admin` é removida na inicialização do sistema.
- Novos usuários não recebem perfil administrador; funcionam por permissões específicas.
- Gabriel pode cadastrar usuários sem anexar assinatura.


## Correção aplicada: laudo Word + PDF pelo modelo original

- A tela **Modelos de laudo** permite importar e selecionar o documento Word que será usado como base do laudo.
- O sistema preenche os mesmos placeholders do programa original: `{EQUIPAMENTO}`, `{MARCA}`, `{MODELO}`, `{PATRIMONIO}`, `{N_SERIE}`, `{LOCAL_DE_DESCARTE}`, `{AVALIACAO}`, `{CHAMADO}`, `{DATA}`, `{HORA}`, `{REAPROVEITADO}`, `{TECNICO}`, `{TELEFONE_TECNICO}`, `{NOTAS}`, `{ASSINATURA}` e `{FOTO}`.
- A geração individual e em lote agora cria **DOCX + PDF** no mesmo fluxo.
- O ZIP de laudos em lote contém os dois formatos e mantém o controle anti-duplicidade por equipamento/nome/hash.
- Foi incluído o modelo oficial enviado pelo proprietário em `TEMPLATES/LAUDO TECNICO TI.docx` e ele fica selecionado como padrão.
- O modelo `TEMPLATES/MODELO_LAUDO_PADRAO.docx` permanece como alternativa editável/fallback.
- A linha de data fixa do modelo oficial é atualizada automaticamente no formato `Fortaleza CE, dia de mês de ano.`.
- No marcador `{FOTO}`, o sistema mantém o texto **Foto do Equipamento:** e insere a primeira foto abaixo do marcador, preservando o layout do Word enviado.


## Atualização - laudos em lote e estoque completo

- Seleção múltipla de equipamentos para gerar laudos Word + PDF em lote.
- Geração em lote disponível em **Equipamentos**, **Laudos** e **Relatórios e laudos**.
- Laudos nomeados com data, hora e técnico para facilitar localização no Google Drive.
- Upload para o Google Drive configurado pelo ID `16CybX9O5JwEJCMpQCYF9z9tNBfAU7ENM`, quando as credenciais da API estiverem instaladas.
- Estoque com as funções do legado: entrada, saída, ajuste, movimentações, origem do equipamento, destino/alvo da saída, chamado, técnico, relatório/exportação e etiqueta ZPL.
