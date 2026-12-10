# People wildcards

Use these tokens in Adaptive Prompts' **Prompt Generator** node. Each token
draws one line. You can mix them with the `__photo/...__` tokens for cameras,
lighting and other photographic choices.

| Token | What it varies |
| --- | --- |
| `__people/cosplay__` | Non-anime characters and their recognizable costume details |
| `__people/casual__` | Everyday outfits from jeans and tees to loungewear and casual layers |
| `__people/dress__` | Sundresses, wrap dresses, cocktail dresses, gowns and other dress types |
| `__people/lingerie__` | Adult lingerie garments and coordinated sets, including bralettes, slips and chemises |
| `__people/outfit__` | Coordinated looks for work, evenings, weekends and different weather |
| `__people/daily_scene__` | A small everyday action with its setting already included |
| `__people/setting__` | An everyday location with details you can pair with your own action |
| `__people/standing__` | Standing posture, weight shift, body turn and points of contact |
| `__people/lying__` | Lying and reclining positions, face up, face down or on one side |
| `__people/seated__` | Poses on a chair, stool, bench, step or floor |
| `__people/gesture__` | Hand movements and small actions |
| `__people/expression__` | Expressions and directions of gaze |
| `__people/accessories__` | Bags, jewelry, scarves, eyewear and hair accessories |

Draw a complete candid moment and let the camera vary.

```text
An adult woman __people/daily_scene__, __people/casual__, __photo/camera__
```

Build a portrait from separate choices. If a pose or gesture names a wall,
table, cup or other prop, give it a matching setting.

```text
An adult woman __people/standing__, __people/outfit__, __people/expression__, __photo/lighting__
```

For cosplay, draw the costume as a full outfit.

```text
An adult cosplayer __people/cosplay__ in a convention hall, __photo/shot__
```

The cosplay selection draws on convention galleries.
[GameSpot](https://www.gamespot.com/gallery/best-dc-best-cosplay-from-comic-con-wonder-woman-b/2900-2161/),
[Rotten Tomatoes](https://editorial.rottentomatoes.com/gallery/san-diego-comic-con-2016-cosplay-photos/),
[Fandango](https://www.fandango.com/movie-photos/new-york-comic-con-2022-cosplay-1490/),
and [Bleeding Cool](https://bleedingcool.com/pop-culture/75-san-diego-comic-con-2023-cosplay-day-1-images-x-men-barbie-more/).

The workflow add-on installers copy this pack into Adaptive Prompts. To
install only this pack, copy the `people` folder into
`custom_nodes/comfyui-adaptiveprompts/wildcards/`. Each text file has one
prompt fragment per line.
