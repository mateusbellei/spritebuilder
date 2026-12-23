# Sprite Builder

Aplicativo desktop e CLI para adicionar outfits, effects e missiles a uma cópia de um catálogo 1098. Um layout explícito permite criar objetos do zero. No modo por modelo, cada PNG herda de um objeto existente as dimensões, camadas, direções, grupos, atributos e tempos. O lote pode substituir a duração de cada fase animada.

## Studio 1.0

Use Python 3.10 ou superior com Tk. Instale o pacote com `python -m pip install .` e execute `spritebuilder-studio`. Para desenvolver a partir do código, instale Pillow e execute `python -m studio1098.gui`.

1. Em **Novo**, selecione a pasta com Tibia.dat, Tibia.spr e Tibia.otfi. Também é possível iniciar com `spritebuilder-studio --client C:\jogo\data\things\1098`.
2. Use **+ Novo** para selecionar um PNG. Informe um ID de modelo ou configure a geometria e as fases. Para um outfit com repouso de um quadro e caminhada de três, preencha **Fases por grupo** com `1, 3` e **Durações** com `120, 100, 120`. Para offsets, addons ou loops, cole o conteúdo do campo `layout` em **Layout avançado**.
3. O menu **Importar** aceita lote JSON, pasta com nomes de objetos e receita do PixelLasso. Para editar uma arte do próprio catálogo, use **Extrair catálogo**, abra o `batch.json` extraído e edite o PNG vinculado. Ao selecionar novamente o objeto, a prévia relê a folha.
4. Revise a direção, o grupo e as camadas. **Avançar** pausa a reprodução e mostra o quadro seguinte. **Exportar PNG** salva o ciclo animado. A lista mostra os IDs previstos na ordem de compilação. Use as setas para trocar a ordem e Ctrl+Z ou Ctrl+Y para desfazer ou refazer edições.
5. Salve com Ctrl+S e reabra com Ctrl+O ou `spritebuilder-studio meu.sbproj`. O projeto guarda caminhos relativos quando possível. Leve também as pastas das imagens e do catálogo se mudar de computador. O histórico de edições dura até o encerramento da sessão. Para usar o mesmo conjunto na CLI, escolha **Projeto → Exportar lote**.
6. Selecione **Validar** e **Compilar**. Informe uma pasta de saída ainda inexistente. A compilação usa a lista do momento do clique e roda em segundo plano. A barra inferior indica a conclusão. Alterações posteriores entram na próxima compilação.

## Primeiro uso da CLI

Use Python 3.10 ou superior. No PowerShell, dentro deste repositório, ajuste o caminho da pasta que contém Tibia.dat, Tibia.spr e Tibia.otfi.

~~~powershell
python -m pip install .
$client = 'C:\jogo\data\things\1098'
spritebuilder $client info
mkdir ensaio
spritebuilder $client export outfit 1031 ensaio/outfit_1031_.png
spritebuilder $client export effect 132 ensaio/effect_132_.png
spritebuilder $client export missile 55 ensaio/missile_55_.png
spritebuilder $client scan ensaio ensaio/lote.json
spritebuilder $client check ensaio/lote.json
spritebuilder $client build ensaio/lote.json ensaio/resultado
spritebuilder ensaio/resultado info
~~~

Os IDs acima são exemplos. Para executar a versão local do código com Pillow instalado, substitua `spritebuilder` por `python spritebuilder.py`.

## Preparar a arte

Use o PNG exportado do client de destino como gabarito. Mantenha a ordem das células, máscaras, transparência, grupos e dimensões. Uma folha antiga com o mesmo ID pode ter pixels diferentes. A validação estrutural não confirma a direção do personagem nem o alinhamento visual.

* `export` mostra grupos e tempos mínimos e máximos em JSON. As células usam blocos de 32 px. O primeiro bloco binário fica no canto inferior direito de cada textura. Os grupos ficam empilhados verticalmente.
* `scan` percorre subpastas e reconhece nomes como `outfit_1031_.png` ou `missile_fire_55_.png`. O número sugere um **modelo** no catálogo de destino. Revise o JSON e a lista de exclusões. Se nenhuma folha for aceita, nenhum arquivo será criado. Para arte inédita, escolha um modelo compatível ou informe um layout.
* `check` valida o lote sem gravar e mostra os novos IDs previstos. Eles dependem da ordem do lote e da base usada. Reutilize a mesma base para reproduzir o resultado.

Exemplo de lote editado para um effect com oito fases e um missile estático, com caminhos relativos ao JSON.

~~~json
[
  {"name":"impacto","kind":"effect","template":132,"png":"effect_132_.png",
   "ms":[80,80,90,90,100,100,110,110]},
  {"name":"disparo","kind":"missile","template":55,"png":"missile_55_.png"}
]
~~~

Use nomes únicos com letras ASCII, números ou sublinhado, sem número inicial. Use PNG RGBA estático com pixels visíveis. Omita `ms` para preservar os tempos do modelo. Para alterá-los, informe de 1 a 60000 ms por fase, concatenando apenas os grupos com mais de uma fase. Cada valor substitui mínimo e máximo.

## Importar um outfit do PixelLasso

Use `export` para obter o gabarito do client antes de gerar a arte. Por exemplo, `spritebuilder $client export outfit 1031 modelo.png` mostra os grupos e salva a folha de referência. Escolha um ID existente na sua base.

Compare o PNG RGBA do PixelLasso com o gabarito. Confira a ordem das direções, os pares de base e máscara e a divisão das linhas entre repouso e caminhada. Uma folha de 256×96 com células de 32 px precisa de adaptação para um modelo de 512×192 com células de 64 px. O comando `check` verifica dimensões, mas não reconhece uma direção invertida.

Salve a folha ajustada em `out/knight-final.png` e crie `lote.json` ao lado da pasta `out`. O campo `template` indica o objeto que fornece a configuração. O novo outfit receberá outro ID.

~~~json
[
  {"name":"knight","kind":"outfit","template":1031,"png":"out/knight-final.png"}
]
~~~

~~~powershell
spritebuilder $client check lote.json
spritebuilder $client build lote.json resultado-knight
~~~

### Conversão automática da receita

Com `out/knight.json` e `out/knight.png` lado a lado, execute `spritebuilder $client pixellasso out/knight.json convertido --name knight --idle 1 --ms 120`. A receita v1 do perfil OT precisa ter quatro direções e validação técnica aprovada. A ferramenta lê o PNG vizinho, ignora caminhos da receita, reordena os pares base/máscara para N, L, S, O e cria `convertido/batch.json`, `outfit.png` e `conversion.json`. O relatório lista modelos de mesma geometria. O lote usa layout próprio e preserva a resolução. Omitir `--idle` mantém um grupo único. Com valor positivo, as primeiras linhas formam o repouso e as demais a caminhada.

Revise a arte e as máscaras antes de compilar. Validação técnica e imagens procedurais de teste não comprovam qualidade artística.

## Conferir a saída

`build` exige um destino novo com pasta pai existente. Ele acrescenta IDs por categoria, reaproveita blocos idênticos dentro do lote, ajusta a tabela SPR, relê o catálogo e compara os pixels importados antes de publicar a pasta. RGB sob alfa zero é descartado. Reserve espaço para outra cópia dos arquivos.

O resultado contém Tibia.dat, Tibia.spr, Tibia.otfi e ids.lua. A tabela Lua separa `outfit`, `effect` e `missile`. Confira os objetos no Object Builder e em um client de teste antes de integrar. Mantenha o OTB existente. A ferramenta não instala arquivos, altera scripts de combate.

Compatibilidade limitada ao perfil extended RGBA 32 px com frame-durations e frame-groups ativos. Use arquivos locais de confiança. Não inclua arte ou catálogos no Git. Para executar a suíte sintética, use `python -m unittest -v`.

## Criar sem modelo

Substitua `template` por `layout`. Este effect usa dois quadros de 64×64 empilhados em um PNG de 64×128.

~~~json
[{"kind":"effect","name":"impact","png":"impact.png","layout":{"width":2,"height":2,"offset":[0,0],"groups":[{"frames":2}]},"ms":[80,120]}]
~~~

Dimensões em tiles de 32 px, padrão 1×1. Use `exact_size` opcional em texturas maiores e `offset` em pixels. Efeitos aceitam padrões `x` e `y`. Para missile, `layout: {}` usa uma grade 3×3 estática (NO, N, NE / O, centro, L / SO, S, SE). Para outfit, use quatro direções N, L, S, O, `layers` 1 ou 2, `addons` adicionais e `mounts` 1 ou 2 padrões. Cada grupo de outfit ocupa uma faixa vertical, primeiro repouso e depois caminhada opcional. Dentro de cada fase, a camada varia antes da direção, seguida por addon e montaria. Para vários padrões Z as texturas são distribuídas em linhas de layers × X × Z colunas.

O padrão é um quadro estático. Grupos animados aceitam `frames`, `loops` (0 contínuo, -1 ida e volta), `start` (índice inicial, -1 aleatório) e `async` (padrão true). Sem `ms`, novos quadros duram 100 ms.

## Prévia animada

Use `spritebuilder $client preview lote.json impact impact.apng`. Selecione `--group 1` para caminhada, `--direction n`, `--layer 1` para máscara, `--addon`, `--mount` ou `--pattern` para inspecionar índices a partir de zero. A prévia repete o ciclo usando a média das durações variáveis e início zero para fase aleatória. Mostra camadas individuais, sem shaders do jogo.

Para um missile use `--direction ne --distance 6`. São oito rumos (n, ne, e, se, s, sw, w, nw) e 1 a 20 passos. A simulação usa a primeira fase e duração em ms de 150 vezes a raiz da distância euclidiana em tiles.

## Dataset local

`spritebuilder $client extract outfit dataset 1031 1032` extrai um diretório por objeto, a folha completa e os quadros não vazios separados por fase e camada. `manifest.json` descreve os grupos e tempos, `frames.jsonl` relaciona os arquivos com direção e índices. Para outfits, filtre `mask: false` para separar a arte das máscaras. `batch.json` permite reimportar as folhas não vazias no mesmo catálogo como novos objetos. Revise as referências e seus direitos de uso antes de treinar ou compartilhar.

## MCP local por stdio

Instale com `python -m pip install ".[mcp]"`. Configure o cliente MCP para iniciar `spritebuilder-mcp --client C:\jogo\1098 --workspace C:\arte\studio`. O catálogo fica fixo durante a sessão. Reinicie o servidor se trocar os arquivos. Use caminhos relativos dentro da pasta de trabalho, com os PNGs dentro da pasta do lote ou em subpastas.

As ferramentas são `inspect_catalog`, `extract_dataset`, `import_pixellasso`, `validate_batch`, `preview` e `build_batch`. A prévia retorna o primeiro quadro e salva a animação em um PNG novo. A compilação escreve uma cópia separada. Use um workspace local de confiança.
