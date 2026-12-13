# People wildcards

Use these tokens in Adaptive Prompts' **Prompt Generator** node. Each token
draws one line. You can mix them with the `__photo/...__` tokens for cameras,
lighting and other photographic choices.

## Make a wildcard file

Save a plain UTF-8 `.txt` file, preferably without a byte order mark, with one
option per line. Each line is a whole option, so it can contain commas.

```text
soft window light from the left
direct flash, hard shadows
warm light from a table lamp
```

Save the example as `my_lighting.txt` in
`custom_nodes/comfyui-adaptiveprompts/wildcards/` and use `__my_lighting__`
in Prompt Generator. For a file in a subfolder, include the folder in the token
and omit the extension. For example, `wildcards/people/my_lighting.txt` is
`__people/my_lighting__`.

## Tokens

| Token | What it varies |
| --- | --- |
| `__people/cosplay__` | Non-anime characters and their recognizable costume details |
| `__people/casual__` | Everyday outfits from jeans and tees to loungewear and casual layers |
| `__people/dress__` | Sundresses, wrap dresses, cocktail dresses, gowns and other dress types |
| `__people/lingerie__` | Adult lingerie garments and coordinated sets, including bralettes, slips and chemises |
| `__people/outfit__` | Coordinated looks for work, evenings, weekends and different weather |
| `__people/daily_scene__` | A small everyday action with its setting already included |
| `__people/action__` | A small everyday task you can place in a setting of your choice |
| `__people/setting__` | An everyday location with details you can pair with your own action |
| `__people/room_details__` | Small signs that someone lives in or regularly uses a room |
| `__people/standing__` | Standing posture, weight shift, body turn and points of contact |
| `__people/lying__` | Lying and reclining positions, face up, face down or on one side |
| `__people/seated__` | Poses on a chair, stool, bench, step or floor |
| `__people/gesture__` | Hand movements and small actions |
| `__people/expression__` | Expressions and directions of gaze |
| `__people/accessories__` | Bags, jewelry, scarves, eyewear and hair accessories |
| `__people/hairstyle__` | Cuts, waves, braids, locs, ponytails and updos |
| `__people/makeup__` | Everyday, vintage and editorial makeup looks |
| `__people/interaction__` | Two people sharing an everyday activity, a gesture or a pose |
| `__people/wardrobe_*__` | One outfit from one randomly chosen decade, from the 1920s through the 2010s |
| `__people/period_scene_*__` | One period setting from the same range of decades |
| `__woman__` | Reuse the same reference-woman identity instructions on every run |
| `__natural_skin__` | Subtle skin texture, tonal variation, and highlights that follow the lighting |
| `__swap_clothes__` | Transfer visible garments and keep the base footwear and accessories |
| `__swap_outfit__` | Transfer the whole look, including footwear and accessories |
| `__swap_top__` | Transfer the top and upper-body layers |
| `__swap_bottom__` | Transfer lower-body garments and visible legwear |
| `__swap_head__` | Transfer the entire head, including face and hair |

Use `__people/wardrobe_1970s__` to stay in a specific decade. Replace
`1970s` with any decade from `1920s` through `2010s`. The outfits draw on
Western fashion references.
[FIT Fashion History Timeline](https://fashionhistory.fitnyc.edu/category/decade-overview/),
[fashion by the decade](https://www.whowhatwear.com/uk/fashion-by-the-decade).

Use the same decade in the wardrobe and period scene tokens to keep the outfit
and setting together. The two `*` tokens draw independently. The period scenes
lean toward North American homes, shops and public spaces.
[SFO Museum's Art Deco collection](https://www.sfomuseum.org/exhibitions/life-and-style-age-art-deco/gallery),
[Museum of the Home](https://museumofthehome.org.uk/whats-on/rooms-through-time/),
[Computer History Museum](https://www.computerhistory.org/timeline/computers/).

## Examples

For a reference-based image edit, use `__woman__` for the identity instruction and
write the requested edit after it. Put the prompt in **Prompt Generator** and
connect its `prompt` output to your workflow's text encoder.

```text
__woman__ Change the background to a softly lit cafe.
```

Pair the identity instruction with a natural skin finish.

```text
__woman__ __natural_skin__
```

For the swap tokens, send the image to edit as **reference 1** and the image
providing the outfit or head as **reference 2**. Put one swap token in
**Prompt Generator**.

```text
__swap_outfit__
```

Use `__swap_head__` by itself when reference 2 supplies the subject's new
identity. The single-line reference edit files are in the installed
`wildcards` root.

Draw a complete candid moment and let the camera vary.

```text
An adult woman __people/daily_scene__, __people/casual__, __photo/camera__
```

Give an everyday action a setting and some lived-in details.

```text
An adult __people/action__ in a small apartment, __people/room_details__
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

Combine a period outfit with hairstyle and makeup choices.

```text
Portrait of an adult woman __people/wardrobe_1970s__, __people/hairstyle__, __people/makeup__
```

Match the wardrobe and setting by decade.

```text
An adult woman __people/wardrobe_1980s__ __people/period_scene_1980s__, __people/action__
```

Start with two adults and let the interaction provide the action.

```text
Two adults __people/interaction__, __photo/shot__
```

## Sources and installation

The cosplay selection draws on convention galleries.
[GameSpot](https://www.gamespot.com/gallery/best-dc-best-cosplay-from-comic-con-wonder-woman-b/2900-2161/),
[Rotten Tomatoes](https://editorial.rottentomatoes.com/gallery/san-diego-comic-con-2016-cosplay-photos/),
[Fandango](https://www.fandango.com/movie-photos/new-york-comic-con-2022-cosplay-1490/),
and [Bleeding Cool](https://bleedingcool.com/pop-culture/75-san-diego-comic-con-2023-cosplay-day-1-images-x-men-barbie-more/).

The workflow add-on installers copy this pack into Adaptive Prompts. To
install only this pack, copy the `people` folder into
`custom_nodes/comfyui-adaptiveprompts/wildcards/`.
