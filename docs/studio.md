# PvM TCG • Website kit

## Create a card

1. Open studio/index.html locally in a modern browser. Copy an actual image and press Ctrl+V (Cmd+V on Mac) while the card faces forward. A copied URL is just text. File selection and drag/drop also work.
2. Switch between Framed and Full art. Adjust each independently under Position & crop. A full-size scan with text already in its pixels belongs in Image placement → Complete scan. Scans have no automatically editable text.
3. Pick one of six material templates before customising the foil. The template supplies colours, rarity and finish. Set the rank, suit, points, edition and number yourself. Changing the template later replaces the preset and intensity.
4. Flip to the reverse and paste, or use Reverse artwork → Load back. A 3:4 back avoids centre cropping. Flip back to see front edits.
5. Under Finish, choose a preset and mask. Done exits brush mode. The same mask applies to both layouts. For layout-specific hand painting, save each layout as its own project.
6. Save project produces editable JSON, including both crops and the reduced working original (up to 1600 px). Data → Open saved project restores it. Keep your original images separately. You can reopen an existing project as a template and change the fields or image for a new card.
7. Export web produces one self-contained .web.json for the selected layout. Switch layouts and repeat to publish both. Files include the public card fields, two front resolutions, a reverse, foil settings, a mask and texture. All imagery is embedded. A PNG alone cannot reproduce live foil. Never publish private metadata or the editable project.
8. Open website/index.html and drop up to 18 web files onto the page. The Demo button repeats six sample designs. Use 9 or 18 slots, tap to flip, or Inspect to see the larger image. Low power disables tilt and foil and swaps sides instantly.

## Embed without the editor

Copy renderer/pvm-binder.js, renderer/pvm-binder.css and exported web files to your website. Serve JSON as application/json. The example below runs over HTTP(S). For file:// use the website binder’s file picker.

    <link rel="stylesheet" href="pvm-binder.css">
    <main id="cards"></main>
    <script src="pvm-binder.js"></script>
    <script type="module">
      const urls = ['./example.web.json']; // replace with this page's file paths
      const cards = await Promise.all(urls.map(async url => {
        const response = await fetch(url);
        if (!response.ok) throw Error('Card request failed');
        return response.json();
      }));
      const page = PvMBinder.mount(document.querySelector('#cards'), cards);
      // page.setLite(true) switches off tilt and foil.
      // page.destroy() removes the view before navigating away.
    </script>

Call mount again on the same container to change pages. Each instance has one active foil canvas at 180 × 240, capped at 30 updates per second. It runs only in response to input. Front thumbnails are 270 × 360, inspection images 600 × 800, backs 450 × 600. Only mount the current page. The JSON includes full image bytes even though the binder defers decoding. Cache by asset revision and serve compressed JSON. For large public collections, split shared reverse images and textures into independently cached assets in your own pipeline. Use trusted, size-limited exports. File validation in the demo is not a server-side upload filter.

## Data hooks

The studio exposes window.PvMCard. Set window.PVM_CARD before its script to prefill a record. Or, once loaded, use these calls in the studio page.

    const api = window.PvMCard;
    api.setFrame('Dragon');
    api.set({collector:'Noir', title:'TzKal-Zuk', rank:'Ace', suit:'Spades',
             symbol:'♠', badge:'A', type:'Melee', number:'209/260'});
    api.layout('window'); // or 'bleed'
    const stop = api.onChange((fields, keys) => console.log(keys));
    const project = api.snapshot();
    const card = api.exportWeb();
    stop();

setArtwork(file, 'window') and setBack(file) accept image blobs and return promises. Await them before export. get() returns all field names. bind('collector', input) links an input and returns a cleanup function. Field changes also dispatch pvm:change. The binder deliberately displays rendered text, so update fields in the studio before publishing a new web card. Changing fields in web JSON alone cannot rewrite pixels. Do not treat exported collector names or timestamps as proof of ownership.

## Neutral catalogue designs

1. Open the Studio from the local server at /studio/ or from disk. For file-only use, click **Load catalogue** and select data/base-set.json.
2. Select the frame tier, enter a deck slot or matching set number and choose **Load design**. For example, Dragon 1 and Dragon 209 both load the Ace of Spades. Prismatic 15 selects the shared Mazcab Joker. Loading replaces identity fields, so do this before writing custom flavour text.
3. Paste approved art, adjust the crops, edit the finish and save an editable project. Use **Export design** for a neutral .design.json file. It omits collector, event, timestamp and source from the fields, thumbnail and front. Use clean source artwork and backs. A complete scan can contain baked-in personal information and is excluded from neutral export.
4. Open a single design in the standalone viewer at /website/ to preview two collectors. Export web continues to produce a personal pvm-web-1 snapshot.
5. Install the design through the [local operator command](../backend/README.md#catalogue-operations). Reload the participant site to see the shared image. Choose a copy in its history to update the provenance strip.

The Studio API exposes `await PvMCard.lookupDesign()` and `PvMCard.exportDesign(design)`. For the standalone binder use `PvMBinder.mount(root, [design,design], {copies:[copyA,copyB]})`. Each copy supplies designId, collector, obtainedAt in UTC, event and source. The optional provenance overlay uses a small static canvas. The single active foil layer remains shared.
