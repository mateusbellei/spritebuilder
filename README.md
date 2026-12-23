# Sprite Builder

CLI para adicionar outfits, effects e missiles a uma cópia de um catálogo 1098. Cada PNG herda de um objeto existente as dimensões, camadas, direções, grupos, atributos e tempos. O lote pode substituir a duração de cada fase animada.

## Primeiro uso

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
* `scan` percorre subpastas e reconhece nomes como `outfit_1031_.png` ou `missile_fire_55_.png`. O número sugere um **modelo** no catálogo de destino. Revise o JSON e a lista de exclusões. Se nenhuma folha for aceita, nenhum arquivo será criado. Para arte inédita, escolha manualmente um modelo compatível.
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

Hoje o lote é separado da receita de geração do PixelLasso. Uma integração futura poderia comparar os metadados da folha com os grupos do catálogo e sugerir o lote antes da compilação.

## Conferir a saída

`build` exige um destino novo com pasta pai existente. Ele acrescenta IDs por categoria, reaproveita blocos idênticos dentro do lote, ajusta a tabela SPR, relê o catálogo e compara os pixels importados antes de publicar a pasta. RGB sob alfa zero é descartado. Reserve espaço para outra cópia dos arquivos.

O resultado contém Tibia.dat, Tibia.spr, Tibia.otfi e ids.lua. A tabela Lua separa `outfit`, `effect` e `missile`. Confira os objetos no Object Builder e em um client de teste antes de integrar. Mantenha o OTB existente. A ferramenta não instala arquivos, altera scripts de combate ou cria estruturas de animação sem modelo.

Compatibilidade limitada ao perfil extended RGBA 32 px com frame-durations e frame-groups ativos. Use arquivos locais de confiança. Não inclua arte ou catálogos no Git. Para executar a suíte sintética, use `python -m unittest -v`.
