# Descarte Web Enterprise Full GitHub

Sistema web de controle de equipamentos descartados convertido a partir do programa desktop original **Sistema Integrado de Controle de Equipamentos Descartados - TI — versão 5.5 Enterprise**.

Esta versão **não inclui funções do projeto JARVIS**. A referência ao repositório JARVIS foi usada apenas como modelo de execução direta via GitHub: clonar, instalar dependências e iniciar localmente pelo navegador.

## Execução direta depois do GitHub

```bat
git clone https://github.com/SEU-USUARIO/SEU-REPOSITORIO.git
cd SEU-REPOSITORIO
start_windows.bat
```

Depois acesse:

```txt
http://127.0.0.1:5000
```

## Regra de usuário mestre

O usuário mestre proprietário é provisionado e restaurado internamente pelo sistema. Esse usuário é protegido por código:

- não pode ser desativado;
- não pode ter login alterado pela interface;
- não pode ter senha alterada pela interface;
- sempre permanece como proprietário/dono do sistema.

As credenciais não são exibidas na tela de login, neste README ou nos scripts. Qualquer usuário chamado `admin` em bases antigas é removido automaticamente na inicialização.

## Laudos e Google Drive

Todos os laudos técnicos são salvos localmente na pasta:

```txt
LAUDOS_GOOGLE_DRIVE
```

A pasta foi preparada para sincronização com a pasta Google Drive configurada pelo proprietário:

```txt
16CybX9O5JwEJCMpQCYF9z9tNBfAU7ENM
```

O sistema evita duplicidade de laudos por:

- equipamento: um laudo ativo por equipamento;
- nome do arquivo;
- hash SHA-256 do PDF.

Se a credencial `credentials/google_service_account.json` existir e a pasta do Drive estiver compartilhada com a conta de serviço, o sistema tenta enviar/atualizar o arquivo no Google Drive. Sem credencial, o laudo permanece salvo localmente para sincronização manual/Drive Desktop.

## Funções principais

- Cadastro, consulta, edição e exclusão lógica de equipamentos descartados.
- Fotos por equipamento.
- Avaliação técnica, chamado, local, técnico, status e reaproveitamento.
- Geração de laudo técnico individual em **Word + PDF no mesmo processo**.
- Geração de laudos em lote ZIP contendo **DOCX + PDF** sem duplicar arquivos.
- Relatórios PDF, Excel, CSV, Word e BIP CSV.
- Estoque completo de peças/equipamentos reaproveitados.
- Entrada, saída e ajuste de estoque.
- Relatório de saídas do estoque.
- Etiquetas Zebra ZPL para equipamentos e itens de estoque.
- Configuração de impressora TCP/IP.
- Cadastro de usuários; quando feito pelo Gabriel, a assinatura é opcional.
- Permissões por usuário.
- Locais de descarte cadastráveis pela tela de equipamento e pela área de configurações.
- Tipos personalizados e avaliações técnicas padrão.
- Backup ZIP completo.
- Validação e importação/merge de backup ZIP com proteção contra path traversal.
- Espelho JSON do banco.
- Auditoria de ações e visualizações.
- Verificação de integridade.
- Reparo de schema/pastas/índices/VACUUM.
- Importação de laudos DOCX com extração de campos e imagens.
- Importação/seleção de **modelo Word de laudo** em `TEMPLATES/`, preenchendo placeholders, fotos e assinatura como no programa original.
- Cache e pesquisa de comodato/SharePoint por PDF.
- Registro de garantia Dell/Lenovo/manual por equipamento.


## Laudo pelo modelo Word oficial

O fluxo de laudo segue o formato do programa original e usa como padrão o documento enviado pelo proprietário:

```txt
TEMPLATES/LAUDO TECNICO TI.docx
```

Esse modelo contém o logo Hapvida, o título **LAUDO TÉCNICO**, os campos de unidade/filial, equipamento, marca, modelo, patrimônio, número de série, avaliação técnica, foto do equipamento, observação, data, empresa, assinatura, técnico e cargo.

Fluxo operacional:

1. Cadastre ou importe o equipamento descartado com fotos.
2. O campo **Local** pode receber um local novo e cadastrá-lo automaticamente.
3. Acesse **Modelos de laudo** apenas se quiser trocar o modelo Word padrão.
4. Gere o laudo pelo detalhe do equipamento, pela tela **Laudos** ou por **Relatórios e laudos**.
5. O sistema preenche o Word, insere a primeira foto no campo **Foto do Equipamento**, insere assinatura quando existir, atualiza a data no formato `Fortaleza CE, dia de mês de ano.`, salva o `.docx` e gera o `.pdf` no mesmo processo.

Marcadores aceitos no Word:

```txt
{EQUIPAMENTO} {MARCA} {MODELO} {PATRIMONIO} {N_SERIE} {SERIAL}
{LOCAL_DE_DESCARTE} {LOCAL} {AVALIACAO} {CHAMADO}
{DATA} {DATA_EXTENSO} {DATA_CIDADE} {HORA}
{REAPROVEITADO} {TECNICO} {TELEFONE_TECNICO}
{NOTAS} {GARANTIA} {ID} {ASSINATURA} {FOTO}
```

Ao clicar em **Gerar laudo**, o sistema entrega um ZIP contendo Word + PDF e registra os dois arquivos na tabela de laudos.

A conversão do Word para PDF usa, nesta ordem:

- LibreOffice/soffice, quando instalado;
- Microsoft Word via COM, quando disponível no Windows;
- fallback PDF técnico em ReportLab, caso nenhum conversor Word esteja disponível.

O pacote gerado contém os dois arquivos: Word e PDF.

## Configuração opcional do Google Drive API

1. Crie uma conta de serviço no Google Cloud.
2. Baixe o JSON da credencial.
3. Salve como:

```txt
credentials/google_service_account.json
```

4. Compartilhe a pasta de laudos do Google Drive com o e-mail da conta de serviço.
5. Reinicie o sistema.

## Observação de produção

O `start_windows.bat` usa o servidor local do Flask, ideal para uso interno/local. Para produção em rede, use um servidor WSGI como Waitress/Gunicorn e configure backup automático do banco.


## Atualização desta versão

- Laudos podem ser gerados em lote pela tela **Equipamentos**, pela tela **Laudos** e pela tela **Relatórios e laudos**.
- Cada laudo gera **DOCX + PDF** usando o modelo oficial `TEMPLATES/LAUDO TECNICO TI.docx`.
- O nome do laudo agora inclui ID, patrimônio/serial, técnico, data e hora, por exemplo: `LAUDO_10_PAT123_Gabriel_20260619_183000.pdf`.
- Os arquivos continuam sendo salvos em `LAUDOS_GOOGLE_DRIVE` e enviados para a pasta Google Drive configurada quando `credentials/google_service_account.json` estiver presente.
- O estoque foi ampliado para preservar o fluxo do programa original: cadastro, origem do equipamento descartado, entrada, saída, ajuste, histórico completo, saídas, entradas, baixo estoque, CSV, Excel, PDF, ZPL e rastreio de destino/chamado/técnico.
- O usuário `admin` continua removido/bloqueado; o usuário mestre Gabriel permanece protegido.
