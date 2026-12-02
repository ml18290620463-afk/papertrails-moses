from pathlib import Path
import base64
import json
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
PREVIEWS = ROOT / 'previews'
PREVIEWS.mkdir(exist_ok=True)
checks = []
errors = []
failed_requests = []


def check(name, condition, detail=None):
    result = {'name': name, 'passed': bool(condition), 'detail': detail}
    checks.append(result)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    if not condition:
        raise AssertionError(name)


def save_canvas_capture(page, filename, data_url):
    (PREVIEWS / filename).write_bytes(base64.b64decode(data_url.split(',', 1)[1]))


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    page.set_default_timeout(120000)
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('console', lambda message: errors.append(message.text) if message.type == 'error' else None)
    page.on('requestfailed', lambda request: failed_requests.append(request.url))
    page.on('response', lambda response: failed_requests.append(f'{response.status} {response.url}') if response.status >= 400 else None)
    page.goto('http://127.0.0.1:8080', wait_until='networkidle')
    page.wait_for_function('window.__papertrails?.state.ready', timeout=120000)
    page.add_style_tag(content='* { transition: none !important; }')
    stats = page.evaluate('window.__papertrails.getStats()')
    check('All 197 season, cottage, manor, farmstead, carriage, mushroom, horse, rabbit, grove, animal and articulated-part textures loaded', stats['assets'] == 197, stats)
    structure = page.evaluate('''() => {
        const a=__papertrails;
        return {size:a.ground.geometry.parameters, unique:['winter_buildings_03'].map(name=>[name,a.cutouts.filter(m=>m.name===name).length]),
        characters:(()=>{let players=0,humanMeshes=0;const humanMaps=new Set(['summer_props_02','summer_props_03','summer_props_07','winter_props_04'].map(name=>a.textures[name]?.uuid));a.scene.traverse(o=>{if(o.name==='papercraft-player')players++;if(o.isMesh){const materials=Array.isArray(o.material)?o.material:[o.material];if(materials.some(m=>m.map&&humanMaps.has(m.map.uuid)))humanMeshes++;}});return {players,humanMeshes};})(),
        material:a.cutouts.every(m=>m.material.type==='MeshStandardMaterial'&&m.material.side===2&&(m.material.alphaTest===.45||(m.userData.tree&&m.material.alphaTest===.02&&m.material.transparent&&!m.material.depthWrite))),
        player:(()=>{let meshes=0,standard=true,shadows=true;a.playerRig.traverse(o=>{if(o.isMesh){meshes++;standard &&= o.material.type==='MeshStandardMaterial';shadows &&= o.castShadow&&o.receiveShadow;}});return {name:a.playerRig.name,meshes,standard,shadows,textures:Object.values(a.playerTextures).map(t=>t.uuid),uniqueTextures:new Set(Object.values(a.playerTextures).map(t=>t.uuid)).size};})(),
        proportions:a.cutouts.every(m=>Math.abs(m.userData.width/m.userData.height-m.material.map.image.width/m.material.map.image.height)<.0001),glows:a.glows.length};
    }''')
    animal_assets = page.evaluate('''() => {
        const a=__papertrails,sets=Object.entries(a.animalTextures);
        return {kinds:sets.map(([kind])=>kind),frames:sets.every(([,frames])=>frames.length===3&&frames.every(t=>t.image.width===frames[0].image.width&&t.image.height===frames[0].image.height)),
          sprites:a.wanderers.filter(w=>w.sprite).length,paper:a.wanderers.filter(w=>w.sprite).every(w=>w.mesh.material.type==='MeshStandardMaterial'&&w.mesh.material.alphaTest===.45&&w.mesh.material.side===2&&w.mesh.castShadow&&w.mesh.receiveShadow&&w.mesh.material.customProgramCacheKey()==='paper-edge-v1')};
    }''')
    check('Seven sprite animal sets retain three normalized paper frames', set(animal_assets['kinds']) == {'horse','cow','sheep','chicken','goose','pigeon','wild_goose'} and animal_assets['frames'] and animal_assets['sprites'] == 34 and animal_assets['paper'], animal_assets)
    check('144 by 144 terrain and grid', structure['size']['width'] == 144 and structure['size']['widthSegments'] == 144, structure['size'])
    check('Single sleigh cutout', all(n == 1 for _, n in structure['unique']), structure['unique'])
    check('Exactly one player and no static human cutouts', structure['characters']['players'] == 1 and structure['characters']['humanMeshes'] == 0, structure['characters'])
    tree_layout = page.evaluate('''() => {
      const a=__papertrails,trees=a.cutouts.filter(m=>m.userData.tree),heights=trees.map(m=>m.userData.treeVisibleHeight),player=a.getStats().player.height;
      return {count:trees.length,min:Math.min(...heights),max:Math.max(...heights),player,minRatio:Math.min(...heights)/player,maxRatio:Math.max(...heights)/player,
        tiers:[...new Set(heights.map(h=>h<7.5?'low':h<9.2?'mid':'high'))],
        stumps:['summer_props_01','winter_props_02','winter_props_03'].map(name=>a.cutouts.filter(m=>m.name===name).length),
        normalized:['summer_props_10','winter_props_01',...Array.from({length:6},(_,i)=>`autumn_trees_p0_${String(i+1).padStart(2,'0')}`),...Array.from({length:6},(_,i)=>`spring_trees_p1_${String(i+1).padStart(2,'0')}`)].every(name=>a.textures[name].isCanvasTexture)};
    }''')
    check('Layered trees fit the player and white stump stickers are gone', tree_layout['count'] >= 80 and tree_layout['minRatio'] >= 3 and tree_layout['maxRatio'] <= 5.1 and set(tree_layout['tiers']) == {'low','mid','high'} and tree_layout['stumps'] == [0,0,0] and tree_layout['normalized'], tree_layout)
    check('Double-sided alpha-tested paper materials', structure['material'])
    check('Every paper cutout has shadows and a warm paper edge', page.evaluate("__papertrails.cutouts.every(m=>m.castShadow&&m.receiveShadow&&m.userData.paperEdge)"))
    check('Articulated 3D papercraft player replaces the flat sprite', structure['player']['name'] == 'papercraft-player' and structure['player']['meshes'] > 30 and structure['player']['standard'] and structure['player']['shadows'] and structure['player']['uniqueTextures'] == 6, structure['player'])
    check('All cutout proportions match source images', structure['proportions'])
    butterfly_assets = page.evaluate('''() => {
      const a=__papertrails,player=a.getStats().player.height;
      return {count:a.butterflies.length,unique:new Set(a.butterflies.map(b=>b.material.map.uuid)).size,
        ratios:a.butterflies.map(b=>b.width/player),visible:a.butterflies.filter(b=>b.group.visible&&b.shadow.visible).length,
        transparent:a.butterflies.every(b=>{const image=b.material.map.image,c=document.createElement('canvas');c.width=image.width;c.height=image.height;const ctx=c.getContext('2d');ctx.drawImage(image,0,0);const d=ctx.getImageData(0,0,c.width,c.height).data;return d[3]===0&&d[(Math.floor(c.height/2)*c.width+Math.floor(c.width/2))*4+3]>200;}),
        splitUV:a.butterflies.every(b=>{const l=b.left.geometry.attributes.uv,r=b.right.geometry.attributes.uv;let left=true,right=true;for(let i=0;i<l.count;i++)left &&= l.getX(i)<=.5001;for(let i=0;i<r.count;i++)right &&= r.getX(i)>=.4999;return left&&right;}),
        paper:a.butterflies.every(b=>b.material.type==='MeshStandardMaterial'&&b.material.transparent&&b.material.side===2&&b.left.castShadow&&b.right.castShadow&&b.material.customProgramCacheKey()==='paper-edge-v1')};
    }''')
    check('Ten transparent butterfly stickers have split wings, paper edges and player-scaled sizes', butterfly_assets['count'] == 10 and butterfly_assets['unique'] == 10 and butterfly_assets['visible'] == 10 and butterfly_assets['transparent'] and butterfly_assets['splitUV'] and butterfly_assets['paper'] and min(butterfly_assets['ratios']) >= .22 and max(butterfly_assets['ratios']) <= .30, butterfly_assets)
    butterfly_motion = page.evaluate('''() => {
      const a=__papertrails,before=a.butterflies.map(b=>b.group.position.toArray());let flapMin=Infinity,flapMax=-Infinity,heightMin=Infinity,heightMax=-Infinity;
      for(let i=0;i<240;i++){a.tick(1/60);for(const b of a.butterflies){flapMin=Math.min(flapMin,b.flap);flapMax=Math.max(flapMax,b.flap);heightMin=Math.min(heightMin,b.group.position.y);heightMax=Math.max(heightMax,b.group.position.y);}}
      return {moved:a.butterflies.filter((b,i)=>Math.hypot(b.group.position.x-before[i][0],b.group.position.y-before[i][1],b.group.position.z-before[i][2])>.05).length,flap:flapMax-flapMin,height:heightMax-heightMin,visible:a.butterflies.filter(b=>b.group.visible).length};
    }''')
    check('Butterflies follow individual flight paths with bob and wing beats', butterfly_motion['moved'] == 10 and butterfly_motion['flap'] > 1.8 and butterfly_motion['height'] > .1 and butterfly_motion['visible'] == 10, butterfly_motion)
    check('Lake terrain matches the blocked water level', page.evaluate("Math.abs(__papertrails.heightAt(-31*__papertrails.WORLD_SCALE,20*__papertrails.WORLD_SCALE)+.24)<.0001"))
    check('All eight buildings have emissive maps', structure['glows'] == 8)
    growth = page.evaluate('''() => {
      const a=__papertrails,S=a.WORLD_SCALE,before=a.state.growth.grown;
      a.teleport(13*S,-27*S);
      for(let i=0;i<120;i++)a.tick(1/60);
      const g=a.growables.find(item=>item.mesh.name==='winter_props_05'),after=a.state.growth.grown;
      for(let i=0;i<120;i++)a.tick(1/60);
      return {total:a.state.growth.total,before,after,after2:a.state.growth.grown,visible:g.mesh.visible,scale:g.mesh.scale.x,grown:g.grown,asset:g.mesh.name,winterShrubs:a.cutouts.filter(m=>m.name==='winter_props_05').length,dogCutouts:a.cutouts.filter(m=>m.name==='winter_props_06').length};
    }''')
    check('Nearby winter shrubs grow once and dog stickers are absent', growth['total'] == 125 and growth['after'] > growth['before'] and growth['after2'] == growth['after'] and growth['visible'] and growth['grown'] and abs(growth['scale'] - 1) < .001 and growth['asset'] == 'winter_props_05' and growth['winterShrubs'] == 29 and growth['dogCutouts'] == 0, growth)
    expansion = page.evaluate('''() => {const a=__papertrails,count=name=>a.cutouts.filter(m=>m.name===name).length;return {oak:count('summer_props_10'),summerFences:count('summer_props_09'),winterFences:count('winter_props_07')};}''')
    check('Raw-sheet expansion trees and fences placed', expansion['oak'] >= 1 and expansion['summerFences'] == 4 and expansion['winterFences'] == 14, expansion)
    season_weights = page.evaluate('''() => {
      const a=__papertrails,S=a.WORLD_SCALE,W=a.WORLD,pts=[[-30,30],[20,15],[-24,-24],[20,-25],[0,0],[-22,1],[24,-7],[4,-20],[2,20],[-45,-45],[45,45],[-135,120]].map(([x,z])=>[x*S,z*S]);
      const samples=pts.map(([x,z])=>({x,z,w:a.getSeasonWeights(x,z)})),sumError=Math.max(...samples.map(s=>Math.abs(s.w.spring+s.w.summer+s.w.autumn+s.w.winter-1)));
      let seamError=0;
      for(let x=-W/2;x<=W/2;x+=8)for(let z=-W/2;z<=W/2;z+=8){const w=a.getSeasonWeights(x,z);for(const [ox,oz] of [[x+W,z],[x,z+W],[x+W,z+W]]){const other=a.getSeasonWeights(ox,oz);for(const key of Object.keys(w))seamError=Math.max(seamError,Math.abs(w[key]-other[key]));}}
      // Verify S-curve domain warping shifts autumn-winter boundary east around z=-20*S
      const warpProbe=a.getSeasonWeights(2*S,-20*S);
      return {samples,sumError,seamError,warpProbe,spring:a.getSeasonWeights(-30*S,30*S),summer:a.getSeasonWeights(20*S,15*S),autumn:a.getSeasonWeights(-24*S,-24*S),winter:a.getSeasonWeights(20*S,-25*S)};
    }''')
    check('Four-season 2D weights sum to one and stay continuous across 2D endless seams', season_weights['sumError'] < 1e-9 and season_weights['seamError'] < 1e-9, season_weights)
    check('S-curve warped quadrants peak cleanly in SW spring, SE summer, NW autumn and NE winter', season_weights['spring']['spring'] > .99 and season_weights['summer']['summer'] > .99 and season_weights['autumn']['autumn'] > .99 and season_weights['winter']['winter'] > .99 and season_weights['warpProbe']['autumn'] > season_weights['warpProbe']['winter'], season_weights)
    autumn = page.evaluate('''() => {
      const a=__papertrails,player=a.getStats().player.height,trees=a.autumnTrees;
      return {sky:!!a.textures.sky_autumn_panorama,trees:trees.length,types:[...new Set(trees.map(t=>t.type))].sort(),ratios:trees.map(t=>t.height/player),treePaper:trees.every(t=>t.mesh.userData.paperEdge&&t.mesh.castShadow&&t.mesh.receiveShadow),
        harvestGroups:a.harvestGroups.length,harvestProps:a.harvestProps.length,harvestTypes:[...new Set(a.harvestProps.map(m=>m.userData.harvestType))].sort(),harvestSizes:[...new Set(a.harvestProps.map(m=>m.userData.height<1.2?'small':m.userData.height<2?'medium':'large'))].sort(),
        flowers:a.flowerInstances.length,batches:a.flowerBatches.length,flowerShadows:a.flowerBatches.every(b=>b.mesh.castShadow&&b.mesh.receiveShadow),pumpkins:a.pumpkins.length,wheat:a.wheatStacks.length,leafPiles:a.leafPiles.length,fields:a.harvestFields.length,mushrooms:a.mushrooms.length,pinecones:a.pinecones.length,detailSpread:[...a.pumpkins,...a.wheatStacks,...a.leafPiles].map(p=>[p.userData.localX,p.userData.localZ]),leaves:a.autumnLeaves.length,leafShadows:a.leafMesh.castShadow&&a.leafMesh.receiveShadow,groundShader:a.ground.material.customProgramCacheKey()};
    }''')
    check('P0 autumn panorama, six gradient trees and layered harvest groups are integrated', autumn['sky'] and autumn['trees'] >= 20 and autumn['types'] == [1,2,3,4,5,6] and min(autumn['ratios']) >= 3.1 and max(autumn['ratios']) <= 5 and autumn['treePaper'] and autumn['harvestGroups'] >= 3 and autumn['harvestProps'] >= 18 and autumn['harvestTypes'] == [1,2,3,4,5,6] and autumn['harvestSizes'] == ['large','medium','small'], autumn)
    check('Dense summer flowers and dispersed autumn ground details remain intact', autumn['flowers'] == 360 and autumn['batches'] == 4 and autumn['flowerShadows'] and autumn['pumpkins'] == 24 and autumn['wheat'] == 18 and autumn['leafPiles'] == 18 and autumn['fields'] == 6 and autumn['mushrooms'] == 24 and autumn['pinecones'] == 20 and max(p[0] for p in autumn['detailSpread'])-min(p[0] for p in autumn['detailSpread']) > 15 and max(p[1] for p in autumn['detailSpread'])-min(p[1] for p in autumn['detailSpread']) > 12 and autumn['leaves'] == 90 and autumn['leafShadows'] and autumn['groundShader'] == 'paper-season-ground-v4', autumn)
    spring_assets = page.evaluate('''() => {
      const a=__papertrails,player=a.getStats().player.height,trees=a.springTrees,flowers=a.springFlowerInstances,allTrees=a.cutouts.filter(m=>m.userData.treeFamily==='spring');
      const clearances=flowers.map(f=>{const top=a.heightAt(f.x,f.z)+f.y+f.baseScale*1.025;let gap=Infinity;for(const tree of allTrees){const d=Math.hypot(a.wrapDelta(tree.position.x-f.x),a.wrapDelta(tree.position.z-f.z));if(d<10)gap=Math.min(gap,a.heightAt(tree.position.x,tree.position.z)+tree.userData.treeVisibleHeight-top);}return gap;}).filter(Number.isFinite),centers=a.springFlowerPatchCenters,spacing=[],patchTypes={};
      for(let i=0;i<centers.length;i++)for(let j=i+1;j<centers.length;j++)spacing.push(Math.hypot(a.wrapDelta(centers[i].x-centers[j].x),a.wrapDelta(centers[i].z-centers[j].z)));
      for(const f of flowers)(patchTypes[f.patch]??=new Set()).add(f.type);
      return {sky:!!a.textures.sky_spring_panorama,trees:trees.length,types:[...new Set(trees.map(t=>t.type))].sort(),ratios:trees.map(t=>t.height/player),willows:trees.filter(t=>t.willow).length,blossoms:[...new Set(trees.filter(t=>[1,2].includes(t.type)).map(t=>t.type))].sort(),
        treePaper:trees.every(t=>t.mesh.userData.paperEdge&&t.mesh.castShadow&&t.mesh.receiveShadow&&t.mesh.material.transparent&&t.mesh.userData.treeFade),flowers:flowers.length,flowerTypes:[...new Set(flowers.map(f=>f.type))].sort((a,b)=>a-b),flowerNames:new Set(flowers.map(f=>f.name)).size,flowerLayers:[...new Set(flowers.map(f=>f.layer))].sort(),flowerPatches:new Set(flowers.map(f=>f.patch)).size,flowerBouquets:new Set(flowers.map(f=>`${f.patch}:${f.bouquet}`)).size,flowerHeights:[Math.min(...flowers.map(f=>f.height)),Math.max(...flowers.map(f=>f.height))],flowerHeightTiers:[...new Set(flowers.map(f=>f.heightTier))].sort(),flowerRoadClearance:Math.min(...flowers.map(f=>a.roadDistance(f.x,f.z))),flowerPatchSpacing:Math.min(...spacing),singleSpeciesPatches:Object.values(patchTypes).filter(types=>types.size===1).length,mixedSpeciesPatches:Object.values(patchTypes).filter(types=>types.size>1).length,flowerTreeClearance:Math.min(...clearances),flowerPaper:a.springFlowerBatches.every(b=>b.mesh.isInstancedMesh&&b.mesh.castShadow&&b.mesh.receiveShadow&&b.mesh.material.alphaTest===.45)};
    }''')
    check('Spring panorama, true peach/blossom/willow species, waterside willows and 12 categorized layered flower zones form tidy gardens', spring_assets['sky'] and spring_assets['trees'] >= 18 and spring_assets['types'] == [1,2,3] and min(spring_assets['ratios']) >= 3.1 and max(spring_assets['ratios']) <= 5 and spring_assets['willows'] >= 4 and spring_assets['blossoms'] == [1,2] and spring_assets['treePaper'] and spring_assets['flowers'] == 864 and spring_assets['flowerTypes'] == list(range(12)) and spring_assets['flowerNames'] == 12 and spring_assets['flowerLayers'] == [0,1,2] and spring_assets['flowerPatches'] == 72 and spring_assets['flowerBouquets'] == 288 and spring_assets['flowerHeights'][0] >= .7 and spring_assets['flowerHeights'][1] <= 3.75 and spring_assets['flowerHeights'][1]-spring_assets['flowerHeights'][0] >= 1.8 and spring_assets['flowerHeightTiers'] == [0,1,2,3] and spring_assets['flowerRoadClearance'] > 1.8 and spring_assets['flowerPatchSpacing'] > 1.75 and spring_assets['singleSpeciesPatches'] == 72 and spring_assets['mixedSpeciesPatches'] == 0 and spring_assets['flowerTreeClearance'] > 2.2 and spring_assets['flowerPaper'], spring_assets)
    farmers = page.evaluate('''() => {
      const a=__papertrails,S=a.WORLD_SCALE;a.hero.position.set(-14*S,a.heightAt(-14*S,-25*S),-25*S);a.tick(1/60);const before=a.farmers.map(f=>[f.x,f.z]),frames={},actions={};let paper=true,normalized=true;
      for(const f of a.farmers){frames[f.kind]=new Set();actions[f.kind]=new Set();f.wait=0;paper &&= f.mesh.material.type==='MeshStandardMaterial'&&f.mesh.material.alphaTest===.45&&f.mesh.castShadow&&f.mesh.receiveShadow;normalized &&= f.frames.every(t=>t.image.width===f.frames[0].image.width&&t.image.height===f.frames[0].image.height);}
      for(let i=0;i<300;i++){a.tick(1/60);for(const f of a.farmers){frames[f.kind].add(f.frameName);actions[f.kind].add(f.actionName);}}
      return {count:a.farmers.length,frameCounts:Object.fromEntries(Object.entries(a.farmerTextures).map(([k,v])=>[k,v.length])),moved:a.farmers.map((f,i)=>Math.hypot(f.x-before[i][0],f.z-before[i][1])),frames:Object.fromEntries(Object.entries(frames).map(([k,v])=>[k,[...v]])),actions:Object.fromEntries(Object.entries(actions).map(([k,v])=>[k,[...v]])),paper,normalized,visible:a.farmers.filter(f=>f.group.visible).length};
    }''')
    check('Wheat and corn farmers walk animated routes while the pitchfork farmer loops work poses', farmers['count'] == 3 and farmers['frameCounts'] == {'wheat':3,'corn':4,'pitchfork':3} and farmers['moved'][0] > .2 and farmers['moved'][1] > .2 and farmers['moved'][2] == 0 and len(farmers['frames']['wheat']) >= 3 and len(farmers['frames']['corn']) == 4 and set(farmers['frames']['pitchfork']) == {'1','2','3'} and {'bend','lift','rest'}.issubset(set(farmers['actions']['pitchfork'])) and farmers['paper'] and farmers['normalized'] and farmers['visible'] == 3, farmers)
    atmosphere = page.evaluate('''() => {
      const a=__papertrails,S=a.WORLD_SCALE;const at=(x,z)=>{x*=S;z*=S;a.hero.position.set(x,a.heightAt(x,z),z);a.tick(1/60);return {weights:{...a.state.seasonWeights},sky:a.panorama.material.uniforms.autumnMix.value,springSky:a.panorama.material.uniforms.springMix.value,sun:a.sun.color.toArray(),sunY:a.sun.position.y-a.hero.position.y,hemi:a.hemi.color.toArray(),hemiGround:a.hemi.groundColor.toArray(),fog:a.scene.fog.color.toArray(),near:a.scene.fog.near,far:a.scene.fog.far,autumnTint:a.groundSeasonUniforms.uSeasonAutumn.value,springTint:a.groundSeasonUniforms.uSeasonSpring.value,winterTint:a.groundSeasonUniforms.uSeasonWinter.value,melt:a.groundSeasonUniforms.uSeasonMelt.value,leaves:a.leafMesh.count,snow:a.snow.geometry.drawRange.count,rain:a.weather.rain.geometry.drawRange.count/2,splashes:a.weather.splashes.count,petals:a.weather.petals.count,birds:a.birds.filter(b=>b.group.visible).length,butterflies:a.butterflies.filter(b=>b.group.visible).length};};
      return {summer:at(20,15),autumn:at(-24,-24),winter:at(20,-25),spring:at(-30,30),springSeam:at(-30,30),autumnWinter:at(5,-22.5),winterSummer:at(23,-7.5),centerCross:at(-1,-2)};
    }''')
    check('Sky, sun, hemisphere light, fog and ground tint cross-fade with all four season weights', atmosphere['summer']['sky'] == 0 and atmosphere['autumn']['sky'] == 1 and atmosphere['winter']['sky'] == 0 and atmosphere['spring']['springSky'] == 1 and atmosphere['summer']['sun'] != atmosphere['autumn']['sun'] and atmosphere['spring']['hemi'] != atmosphere['winter']['hemi'] and atmosphere['autumn']['hemiGround'] != atmosphere['winter']['hemiGround'] and atmosphere['summer']['fog'] != atmosphere['autumn']['fog'] and atmosphere['spring']['sunY'] < atmosphere['summer']['sunY'] < atmosphere['autumn']['sunY'] < atmosphere['winter']['sunY'] and abs(atmosphere['autumn']['autumnTint']-1) < .001 and abs(atmosphere['spring']['springTint']-1) < .001 and abs(atmosphere['winter']['winterTint']-1) < .001 and atmosphere['centerCross']['melt'] > .15, atmosphere)
    check('Autumn leaves, winter snow, spring rain, splashes, petals and wildlife respond continuously to seasonal weights', atmosphere['summer']['leaves'] == 0 and atmosphere['autumn']['leaves'] == 90 and atmosphere['winter']['leaves'] == 0 and atmosphere['summer']['snow'] == 0 and atmosphere['winter']['snow'] == 780 and atmosphere['spring']['rain'] == 320 and atmosphere['spring']['splashes'] == 42 and atmosphere['spring']['petals'] == 140 and atmosphere['summer']['rain'] == 0 and atmosphere['winter']['birds'] == 0 and atmosphere['spring']['birds'] == 3 and atmosphere['winter']['butterflies'] == 0 and atmosphere['autumn']['butterflies'] == 10 and 0 < atmosphere['autumnWinter']['butterflies'] < 10, atmosphere)
    seasonal_ecology = page.evaluate('''() => {
      const a=__papertrails,S=a.WORLD_SCALE,snapshot=(x,z)=>{x*=S;z*=S;a.hero.position.set(x,a.heightAt(x,z),z);for(let i=0;i<180;i++)a.tick(1/60);const trees=a.cutouts.filter(m=>m.userData.tree),visibleTrees=trees.filter(m=>m.visible);return {season:a.state.season,visibleTrees:visibleTrees.length,treeFamilies:[...new Set(visibleTrees.map(m=>m.userData.treeFamily))],activeFade:Math.min(...visibleTrees.map(m=>m.userData.treeFade.value)),inactiveFade:Math.max(...trees.filter(m=>m.userData.treeFamily!==a.state.season).map(m=>m.userData.treeFade.value)),springBatches:a.springFlowerBatches.filter(b=>b.mesh.visible).length,summerBatches:a.flowerBatches.filter(b=>b.mesh.visible).length,props:a.seasonalProps.filter(p=>p.group.visible).length,wanderers:a.wanderers.filter(w=>w.group.visible).length,foxes:a.wanderers.filter(w=>w.kind==='fox'&&w.group.visible).length,squirrels:a.wanderers.filter(w=>w.kind==='squirrel'&&w.group.visible).length,dogs:a.dogs.filter(d=>d.group.visible).length,farmers:a.farmers.filter(f=>f.group.visible).length,smoke:a.smokes.filter(s=>s.s.visible).length,dogCutouts:a.cutouts.filter(m=>m.name==='winter_props_06'&&m.visible).length};};
      a.wanderers.forEach(w=>{w.growth.grown=true;w.growth.age=.8;});
      const spring=snapshot(-30,30),summer=snapshot(20,15),autumn=snapshot(-24,-24),winter=snapshot(20,-25);snapshot(-30,30);
      const scaleOf=item=>{const m=item.batch.instanceMatrix.array,o=item.index*16;return Math.hypot(m[o],m[o+1],m[o+2]);},lush=a.springFlowerInstances.filter(f=>f.layer===0&&a.getSeasonWeights(f.x,f.z).spring>.9&&Math.hypot(a.wrapDelta(f.x+30*S),a.wrapDelta(f.z-30*S))>12).reduce((best,f)=>f.height>best.height?f:best),budScale=scaleOf(lush),before=lush.batch.instanceMatrix.array.slice(lush.index*16,lush.index*16+16);lush.wobbleAge=0;a.hero.position.set(lush.x+.8,a.heightAt(lush.x+.8,lush.z),lush.z);for(let i=0;i<24;i++)a.tick(1/60);const lushScale=scaleOf(lush),after=lush.batch.instanceMatrix.array.slice(lush.index*16,lush.index*16+16),matrixChanged=before.some((v,i)=>Math.abs(v-after[i])>.0001),rainPositions=a.weather.rain.geometry.attributes.position.array,rainVertices=a.weather.rain.geometry.drawRange.count;let rainRadius=0;for(let i=0;i<rainVertices;i++){const j=i*3;rainRadius=Math.max(rainRadius,Math.hypot(a.wrapDelta(rainPositions[j]-a.hero.position.x),a.wrapDelta(rainPositions[j+2]-a.hero.position.z)));}
      return {spring,summer,autumn,winter,budScale,lushScale,recoil:lush.wobbleAge,matrixChanged,rainRadius,rainFollows:rainRadius<30,snowSizes:a.weather.snow.geometry.attributes.aSize.count,weatherApi:!!a.weather.rain&&!!a.weather.splashes&&!!a.weather.petals};
    }''')
    check('Each season shows only its own trees, flowers, props and livestock while winter stays quiet', seasonal_ecology['spring']['treeFamilies']==['spring'] and seasonal_ecology['summer']['treeFamilies']==['summer'] and seasonal_ecology['autumn']['treeFamilies']==['autumn'] and seasonal_ecology['winter']['treeFamilies']==['winter'] and all(seasonal_ecology[s]['activeFade']>.9 and seasonal_ecology[s]['inactiveFade']<.03 for s in ['spring','summer','autumn','winter']) and seasonal_ecology['spring']['springBatches']==12 and seasonal_ecology['spring']['summerBatches']==0 and seasonal_ecology['summer']['springBatches']==0 and seasonal_ecology['summer']['summerBatches']==4 and seasonal_ecology['autumn']['props']>=90 and seasonal_ecology['winter']['props']==0 and seasonal_ecology['summer']['wanderers']==38 and seasonal_ecology['summer']['foxes']==3 and seasonal_ecology['summer']['squirrels']==0 and seasonal_ecology['winter']['wanderers']==4 and seasonal_ecology['winter']['foxes']==0 and seasonal_ecology['winter']['squirrels']==4 and all(seasonal_ecology[s]['foxes']==0 and seasonal_ecology[s]['squirrels']==0 for s in ['spring','autumn']) and all(seasonal_ecology[s]['dogs']==2 for s in ['spring','summer','autumn','winter']) and seasonal_ecology['winter']['farmers']==0 and seasonal_ecology['winter']['smoke']==0, seasonal_ecology)
    check('No static dog cutouts appear in any season', all(seasonal_ecology[s]['dogCutouts'] == 0 for s in ['spring','summer','autumn','winter']), {season:seasonal_ecology[season]['dogCutouts'] for season in ['spring','summer','autumn','winter']})
    check('Lush spring flowers bloom on exploration, recoil on contact and rain follows', seasonal_ecology['lushScale']>1.55 and seasonal_ecology['lushScale']>=seasonal_ecology['budScale']*1.35 and seasonal_ecology['recoil']>0 and seasonal_ecology['matrixChanged'] and seasonal_ecology['rainFollows'] and seasonal_ecology['snowSizes']==780 and seasonal_ecology['weatherApi'], seasonal_ecology)
    articulated_assets = page.evaluate('''() => {
      const a=__papertrails,keys=['fox','squirrel','dog_golden','dog_black'],all=[...a.wanderers,...a.dogs],canvas=document.createElement('canvas'),ctx=canvas.getContext('2d',{willReadFrequently:true}),parts={},rigs={};
      for(const key of keys){
        const def=a.animalRigManifest[key],item=all.find(v=>v.rigKey===key);parts[key]=Object.keys(def.parts).map(name=>{const tex=a.textures[`${key}_rig_${name}`];canvas.width=tex.image.width;canvas.height=tex.image.height;ctx.clearRect(0,0,canvas.width,canvas.height);ctx.drawImage(tex.image,0,0);const data=ctx.getImageData(0,0,canvas.width,canvas.height).data;let pixels=0,max=0;for(let i=3;i<data.length;i+=4){pixels+=data[i]>20;max=Math.max(max,data[i]);}return {name,pixels,max,width:canvas.width,height:canvas.height,sourceWidth:def.width,sourceHeight:def.sourceHeight,layer:def.parts[name].layer};});
        let finite=true;item.group.updateMatrixWorld(true);item.group.traverse(o=>{if(o.matrixWorld)finite &&= o.matrixWorld.elements.every(Number.isFinite);});
        rigs[key]={meshes:item.meshes.length,joints:Object.keys(item.pivots).sort(),textured:item.textured,rigged:item.rigged,finite,layers:new Set(item.meshes.map(m=>m.position.z)).size,shadows:item.meshes.every(m=>m.castShadow&&m.receiveShadow),independent:[item.pivots.head,item.pivots.tail,...(item.legs||[])].every(joint=>joint&&joint!==item.body&&joint.parent===item.body),habitatClear:!a.isLake(item.x,item.z)&&!a.obstacles.some(ob=>{const dx=item.x-ob.x,dz=item.z-ob.z,c=Math.cos(ob.yaw),s=Math.sin(ob.yaw),u=dx*c-dz*s,v=dx*s+dz*c;return Math.abs(u)<ob.rx+item.radius&&Math.abs(v)<ob.rz+item.radius;})};
      }
      return {manifest:Object.keys(a.animalRigManifest).sort(),parts,rigs};
    }''')
    check('Fox, squirrel and both dogs are sliced into seven aligned transparent paper parts', articulated_assets['manifest'] == ['dog_black','dog_golden','fox','squirrel'] and all(len(articulated_assets['parts'][key])==7 and all(part['pixels']>20 and part['max']>200 and part['width']==part['sourceWidth'] and part['height']==part['sourceHeight'] and isinstance(part['layer'],int) for part in articulated_assets['parts'][key]) for key in articulated_assets['manifest']) and all(len({part['layer'] for part in articulated_assets['parts'][key]})>=6 for key in articulated_assets['manifest']), articulated_assets)
    check('Articulated animals use independent hierarchical joints, shadows and clear habitats', all(rig['meshes']==7 and rig['textured'] and rig['rigged'] and rig['finite'] and rig['layers']>=6 and rig['shadows'] and rig['independent'] and rig['habitatClear'] for rig in articulated_assets['rigs'].values()), articulated_assets['rigs'])
    articulated_motion = page.evaluate('''() => {
      const a=__papertrails,S=a.WORLD_SCALE,result={};
      const range=(values)=>values.length?Math.max(...values)-Math.min(...values):0;
      for(const [kind,px,pz] of [['fox',20,15],['squirrel',20,-25],['dog',20,15]]){
        a.teleport(px*S,pz*S);for(let i=0;i<180;i++)a.tick(1/60);
        const items=kind==='dog'?a.dogs:a.wanderers.filter(w=>w.kind===kind),tracks=items.map(()=>({leg:[],head:[],tail:[],body:[],arm:[]})),actions=new Set();let finite=true;
        const sample=()=>{a.tick(1/60);items.forEach((item,i)=>{if(!item.group.visible)return;const q=tracks[i];q.leg.push(item.legs[0].rotation.z);q.head.push(item.head.rotation.z);q.tail.push(item.tail.rotation.z);q.body.push(item.body.rotation.z);if(item.arms)item.arms.forEach(arm=>q.arm.push(arm.rotation.z));actions.add(item.actionName);item.group.updateMatrixWorld(true);item.group.traverse(o=>{if(o.matrixWorld)finite &&= o.matrixWorld.elements.every(Number.isFinite);});});};
        for(let frame=0;frame<600;frame++){for(const item of items){item.wait=Math.min(item.wait,.15);if(Math.hypot(item.tx-item.x,item.tz-item.z)<.15){item.tx=item.x;item.tz=item.z;item.wait=0;}}sample();}
        for(const item of items)item.wait=30;for(let frame=0;frame<120;frame++)sample();
        if(kind==='dog')for(const item of items){for(let frame=0;frame<240;frame++){a.hero.position.set(item.x+.8,a.heightAt(item.x+.8,item.z),item.z);item.wait=Math.min(item.wait,.1);if(Math.hypot(item.tx-item.x,item.tz-item.z)<.15){item.tx=item.x;item.tz=item.z;item.wait=0;}sample();}}
        result[kind]={visible:items.filter(item=>item.group.visible).length,leg:Math.max(...tracks.map(q=>range(q.leg))),head:Math.max(...tracks.map(q=>range(q.head))),tail:Math.max(...tracks.map(q=>range(q.tail))),body:Math.max(...tracks.map(q=>range(q.body))),arm:Math.max(...tracks.map(q=>range(q.arm))),actions:[...actions],finite};
      }
      const seasons={};for(const [season,px,pz] of [['spring',-30,30],['summer',20,15],['autumn',-24,-24],['winter',20,-25]]){a.teleport(px*S,pz*S);for(let i=0;i<120;i++)a.tick(1/60);seasons[season]=a.dogs.filter(d=>d.group.visible&&d.seasonVisibility===1).length;}
      return {...result,seasons};
    }''')
    check('Fox and squirrel joints move independently in their exclusive seasons', articulated_motion['fox']['visible']==3 and articulated_motion['squirrel']['visible']==4 and all(articulated_motion[k]['leg']>.15 and articulated_motion[k]['head']>.02 and articulated_motion[k]['tail']>.2 and articulated_motion[k]['body']>.005 and articulated_motion[k]['finite'] for k in ['fox','squirrel']) and articulated_motion['squirrel']['arm']>.05 and {'walk','rest'}.issubset(set(articulated_motion['fox']['actions'])) and {'walk','rest'}.issubset(set(articulated_motion['squirrel']['actions'])), articulated_motion)
    check('Both articulated dogs rest, walk and run with visible joints in every season', articulated_motion['dog']['visible']==2 and articulated_motion['dog']['leg']>.25 and articulated_motion['dog']['head']>.02 and articulated_motion['dog']['tail']>.3 and articulated_motion['dog']['body']>.005 and articulated_motion['dog']['finite'] and {'rest','walk','run'}.issubset(set(articulated_motion['dog']['actions'])) and articulated_motion['seasons']=={'spring':2,'summer':2,'autumn':2,'winter':2}, articulated_motion)
    autumn_season = page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;a.hero.position.set(-14*S,a.heightAt(-14*S,-25*S),-25*S);for(let i=0;i<60;i++)a.tick(1/60);a.render();return {season:a.state.season,label:document.getElementById('season').textContent,x:a.wrap(a.hero.position.x),z:a.wrap(a.hero.position.z),S};}''')
    check('The game opens in the autumn heartland', autumn_season['season'] == 'autumn' and '秋境' in autumn_season['label'] and abs(autumn_season['z'] + 25 * autumn_season['S']) < .01, autumn_season)
    page.screenshot(path=str(PREVIEWS / '15-autumn-day.png'))
    for (px, pz), name in [((-3, -2), '25-summer-autumn-transition.png'), ((4, -20), '26-autumn-winter-transition.png'), ((-30, 30), '27-spring-day.png'), ((-22, 1), '28-autumn-spring-transition.png'), ((2, 20), '29-summer-spring-transition.png')]:
        page.evaluate('''([px,pz]) => {const a=__papertrails,S=a.WORLD_SCALE;a.hero.position.set(px*S,a.heightAt(px*S,pz*S),pz*S);a.state.view=0;a.state.yaw=0;a.state.zoom=1;for(let i=0;i<180;i++)a.tick(1/60);a.render();}''', [px, pz])
        page.screenshot(path=str(PREVIEWS / name))
    page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;a.hero.position.set(-21.3*S,a.heightAt(-21.3*S,25*S),25*S);a.state.view=2;a.state.zoom=.88;a.state.yaw=Math.PI/2;for(let i=0;i<180;i++)a.tick(1/60);a.render();}''')
    page.screenshot(path=str(PREVIEWS / '30-spring-rain-closeup.png'))
    page.evaluate('''() => {const a=__papertrails,f=a.farmers[0];a.hero.position.set(f.x+2.2,a.heightAt(f.x+2.2,f.z),f.z);a.state.view=2;a.state.zoom=.62;a.state.yaw=0;for(let i=0;i<120;i++)a.tick(1/60);a.render();}''')
    page.screenshot(path=str(PREVIEWS / '24-farmers-closeup.png'))
    endless = page.evaluate('''() => {const a=__papertrails,W=a.WORLD,S=a.WORLD_SCALE;let minH=Infinity,maxH=-Infinity;for(let x=-W/2;x<=W/2;x+=12)for(let z=-W/2;z<=W/2;z+=12){const h=a.getTerrainHeight(x,z);minH=Math.min(minH,h);maxH=Math.max(maxH,h);}return {tiles:a.groundTiles.length,radius:a.panorama.geometry.parameters.radiusTop,wrap:a.wrap(W+5),delta:a.wrapDelta(W+10),heightDelta:Math.abs(a.getTerrainHeight(5,7)-a.getTerrainHeight(W+5,W+7)),relief:maxH-minH,lakeWrap:a.isLake(-31*S,20*S)===a.isLake(-31*S+W,20*S+W),pens:Object.keys(a.penBounds),props:a.worldProps.length,animals:a.wanderers.length,birds:a.birds.length};}''')
    check('Endless world uses nine tiles and a radius-220 sky', endless['tiles'] == 9 and endless['radius'] == 220 and endless['wrap'] == 5 and endless['delta'] == 10, endless)
    check('Periodic rolling terrain height and lake masks repeat seamlessly across world seams', endless['heightDelta'] < .000001 and endless['relief'] > 1.0 and endless['lakeWrap'], endless)
    crossing = page.evaluate('''() => {const a=__papertrails,W=a.WORLD,S=a.WORLD_SCALE;a.keys.clear();const sx=W/2-3,ex=W/2+3,sz=10*S;a.teleport(sx,sz);a.hero.position.set(sx,a.heightAt(sx,sz),sz);a.tick(1/60);const route=a.route({x:sx,z:sz},{x:ex,z:sz}),ok=a.setRoute(ex,sz);for(let i=0;i<600&&a.state.path.length;i++)a.tick(1/60);return {ok,route,x:a.hero.position.x,z:a.hero.position.z,ex,sz,left:a.state.path.length};}''')
    check('A* crosses the repeating world boundary', crossing['ok'] and len(crossing['route']) and crossing['left'] == 0 and crossing['x'] > crossing['ex'] - .2 and abs(crossing['z'] - crossing['sz']) < .2, crossing)
    beyond = page.evaluate('''() => {const a=__papertrails,W=a.WORLD,S=a.WORLD_SCALE;a.teleport(W-1,10*S);a.state.yaw=0;a.keys.clear();a.keys.add('KeyD');for(let i=0;i<120;i++)a.tick(1/60);a.keys.clear();return {W,x:a.hero.position.x,z:a.hero.position.z,sky:a.panorama.position.toArray(),tile:a.groundTiles[4].position.toArray()};}''')
    check('Walking continues beyond the original map edge', beyond['x'] > beyond['W'] and beyond['tile'][0] == beyond['W'] and abs(beyond['sky'][0] - beyond['x']) < .001 and abs(beyond['sky'][2] - beyond['z']) < .001, beyond)
    ranch = page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;a.teleport(15*S,16*S);for(let i=0;i<180;i++)a.tick(1/60);const before=a.wanderers.map(w=>[w.x,w.z]);for(let i=0;i<240;i++)a.tick(1/60);const counts={};a.wanderers.forEach(w=>counts[w.kind]=(counts[w.kind]||0)+1);return {kinds:[...new Set(a.wanderers.map(w=>w.kind))],counts,inside:a.wanderers.every(w=>w.x>=w.bounds.minX&&w.x<=w.bounds.maxX&&w.z>=w.bounds.minZ&&w.z<=w.bounds.maxZ),moved:a.wanderers.filter((w,i)=>Math.hypot(w.x-before[i][0],w.z-before[i][1])>.03).length,visible:a.wanderers.filter(w=>w.group.visible).length,props:a.worldProps.length};}''')
    check('Stocked pens and seasonal habitats keep a moderate animal population inside moving bounds', set(ranch['kinds']) == {'horse','cow','sheep','chicken','duck','goose','cat','fox','squirrel'} and ranch['counts'] == {'horse':3,'cow':6,'sheep':7,'chicken':11,'goose':7,'duck':1,'cat':1,'fox':3,'squirrel':4} and ranch['inside'] and ranch['moved'] >= 8 and ranch['visible'] >= 15 and ranch['props'] >= 100, ranch)
    horse_pen = page.evaluate('''() => {
      const a=__papertrails,horses=a.wanderers.filter(w=>w.kind==='horse');
      const borderClean=horses.every(h=>h.frames.every(t=>{const img=t.image,c=document.createElement('canvas');c.width=img.width;c.height=img.height;const ctx=c.getContext('2d');ctx.drawImage(img,0,0);const d=ctx.getImageData(0,0,c.width,c.height).data;for(let x=0;x<c.width;x++)if(d[x*4+3]>8||d[((c.height-1)*c.width+x)*4+3]>8)return false;for(let y=0;y<c.height;y++)if(d[(y*c.width)*4+3]>8||d[(y*c.width+c.width-1)*4+3]>8)return false;return true;}));
      return {count:horses.length,variants:horses.map(h=>h.variant).sort(),heights:horses.map(h=>h.height),borderClean};
    }''')
    check('Three cleanly cut coat-varied horses occupy the horse pen with distinct sizes', horse_pen['count']==3 and horse_pen['variants']==['black','brown','white'] and len(set(horse_pen['heights']))==3 and max(horse_pen['heights'])-min(horse_pen['heights'])>.9 and horse_pen['borderClean'], horse_pen)
    page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;a.teleport(15*S,16*S);a.state.view=0;a.state.zoom=1;a.state.yaw=.6;for(let i=0;i<180;i++)a.tick(1/60);a.render();}''')
    page.screenshot(path=str(PREVIEWS / '19-animal-ranch.png'))
    page.evaluate('''() => {const a=__papertrails;a.state.view=2;a.state.zoom=.85;a.state.yaw=-.9;for(let i=0;i<120;i++)a.tick(1/60);a.render();}''')
    page.screenshot(path=str(PREVIEWS / '21-animal-closeup.png'))
    page.evaluate('''() => {const a=__papertrails;a.state.view=0;a.state.zoom=1;a.state.yaw=0;for(let i=0;i<60;i++)a.tick(1/60);}''')
    sheep = page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;a.teleport(15*S,16*S);for(let i=0;i<180;i++)a.tick(1/60);return a.wanderers.filter(w=>w.kind==='sheep').map(w=>({visible:w.group.visible,scale:w.group.scale.x}));}''')
    check('Seven sheep grow when the summer pasture is explored', len(sheep) == 7 and all(s['visible'] and .94 < s['scale'] < 1.06 for s in sheep), sheep)
    collisions = page.evaluate('''() => {const a=__papertrails,horse=a.wanderers.find(w=>w.kind==='horse'),fence=a.obstacles.find(o=>o.rx===.1);return {fences:a.obstacles.filter(o=>o.rx===.1).length,fenceBlocked:!a.clearAt(fence.x,fence.z),dynamic:a.dynamicObstacles.length,animalBlocked:!a.clearAt(horse.x,horse.z),radius:horse.radius};}''')
    check('Fences, harvest props, seasonal animals and dogs block the walker', collisions['fences'] == 12 and collisions['fenceBlocked'] and collisions['dynamic'] == 48 and collisions['animalBlocked'] and collisions['radius'] >= .5, collisions)
    motion = page.evaluate('''() => {
      const a=__papertrails,visible=a.wanderers.filter(w=>w.group.visible),tracks=visible.map(()=>({breathMin:Infinity,breathMax:-Infinity,headMin:Infinity,headMax:-Infinity,tailMin:Infinity,tailMax:-Infinity,scaleMin:Infinity,scaleMax:-Infinity})),actions=new Set(),frames=new Set();let grazing=0,bounce=0;
      const sample=frame=>{a.tick(1/60);visible.forEach((w,i)=>{const q=tracks[i];q.breathMin=Math.min(q.breathMin,w.breathing);q.breathMax=Math.max(q.breathMax,w.breathing);q.headMin=Math.min(q.headMin,w.headTilt);q.headMax=Math.max(q.headMax,w.headTilt);q.tailMin=Math.min(q.tailMin,w.tailAngle);q.tailMax=Math.max(q.tailMax,w.tailAngle);q.scaleMin=Math.min(q.scaleMin,w.group.scale.y);q.scaleMax=Math.max(q.scaleMax,w.group.scale.y);actions.add(w.actionName);if(w.sprite)frames.add(`${w.kind}:${w.frameName}`);if(w.grazing)grazing++;bounce=Math.max(bounce,w.bounce);});};
      for(let frame=0;frame<240;frame++){visible.forEach(w=>{if(w.kind!=='cat'){w.wait=-1;const cx=(w.bounds.minX+w.bounds.maxX)/2,cz=(w.bounds.minZ+w.bounds.maxZ)/2;w.tx=w.x<cx?w.bounds.maxX-.5:w.bounds.minX+.5;w.tz=w.z<cz?w.bounds.maxZ-.5:w.bounds.minZ+.5;}});sample(frame);}
      for(let frame=0;frame<240;frame++){visible.forEach(w=>{w.wait=20;if(w.kind==='cat'){w.action=Math.floor(frame/80)%3;w.actionAge=0;}});sample(frame);}
      return {visible:visible.length,grazing,actions:[...actions],frames:[...frames],bounce,breath:Math.max(...tracks.map(q=>q.breathMax-q.breathMin)),head:Math.max(...tracks.map(q=>q.headMax-q.headMin)),tail:Math.max(...tracks.map(q=>q.tailMax-q.tailMin)),squash:Math.max(...tracks.map(q=>q.scaleMax-q.scaleMin))};
    }''')
    check('Sprite livestock use gait frames, graze and breathe while cats sit, lie and stretch', motion['visible'] >= 10 and motion['grazing'] > 0 and {'graze','sit','lie','stretch'}.issubset(set(motion['actions'])) and len(motion['frames']) >= 6 and motion['breath'] > 1 and motion['head'] > .1 and motion['tail'] > .1 and motion['squash'] > .02 and motion['bounce'] > .002, motion)
    bird_motion = page.evaluate('''() => {const a=__papertrails;let bank=0,flapMin=Infinity,flapMax=-Infinity;const frames=new Set();for(let i=0;i<900;i++){a.tick(1/60);for(const b of a.birds){bank=Math.max(bank,Math.abs(b.bank));flapMin=Math.min(flapMin,b.flap);flapMax=Math.max(flapMax,b.flap);frames.add(`${b.kind}:${b.frameName}`);}}return {count:a.birds.length,bank,flap:flapMax-flapMin,frames:[...frames]};}''')
    check('Pigeons and wild geese cycle flight frames, flap and bank naturally', bird_motion['count'] == 3 and bird_motion['bank'] > .05 and bird_motion['flap'] > 1.5 and len(bird_motion['frames']) >= 5, bird_motion)
    proximity = page.evaluate('''() => {
      const a=__papertrails,S=a.WORLD_SCALE,animal=a.wanderers.find(w=>w.kind==='horse'),flower=a.flowerInstances[0];animal.wobbleAge=0;a.hero.position.set(animal.x+1.1,a.heightAt(animal.x+1.1,animal.z),animal.z);let animalWobble=0,animalMaxAge=0;for(let i=0;i<40;i++){a.tick(1/60);animalWobble=Math.max(animalWobble,Math.abs(animal.wobbleAngle));animalMaxAge=Math.max(animalMaxAge,animal.wobbleAge);}
      flower.wobbleAge=0;a.hero.position.set(flower.x+.8,a.heightAt(flower.x+.8,flower.z),flower.z);for(let i=0;i<20;i++)a.tick(1/60);
      a.hero.position.set(14*S,a.heightAt(14*S,4.5*S),4.5*S);for(let i=0;i<60;i++)a.tick(1/60);a.render();
      return {animalAge:animalMaxAge,animalWobble,flowerAge:flower.wobbleAge};
    }''')
    check('Nearby animals and flower clusters recoil with decaying wobble', proximity['animalAge'] > 0 and proximity['animalWobble'] > .01 and proximity['flowerAge'] > 0, proximity)
    page.screenshot(path=str(PREVIEWS / '16-dense-garden.png'))
    living = page.evaluate('''() => {const a=__papertrails,beforeBirds=a.birds.map(b=>b.group.position.toArray());for(let i=0;i<120;i++)a.tick(1/60);return {birds:a.birds.filter((b,i)=>b.group.position.distanceTo({x:beforeBirds[i][0],y:beforeBirds[i][1],z:beforeBirds[i][2]})>.1).length};}''')
    check('Birds fly through the valley', living['birds'] == 3, living)
    page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;a.teleport(14*S,4.5*S);for(let i=0;i<90;i++)a.tick(1/60);a.render();}''')
    page.screenshot(path=str(PREVIEWS / '01-summer-day.png'))
    page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;a.teleport(18.5*S,3.5*S);a.state.view=1;a.state.zoom=.92;a.state.yaw=0;for(let i=0;i<180;i++)a.tick(1/60);a.render();}''')
    page.screenshot(path=str(PREVIEWS / '40-summer-cottage.png'))
    page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;a.teleport(-13.5*S,37.5*S);a.state.view=1;a.state.zoom=.95;a.state.yaw=0;for(let i=0;i<180;i++)a.tick(1/60);a.render();}''')
    page.screenshot(path=str(PREVIEWS / '41-spring-manor.png'))
    page.evaluate('''() => {const a=__papertrails,b=a.butterflies[0];a.hero.position.set(b.group.position.x,a.heightAt(b.group.position.x,b.group.position.z),b.group.position.z);a.state.view=2;a.state.zoom=.58;a.state.yaw=0;a.keys.clear();for(let i=0;i<180;i++)a.tick(1/60);for(let i=0;i<90&&Math.abs(b.flap)>.08;i++)a.tick(1/60);a.render();}''')
    page.screenshot(path=str(PREVIEWS / '22-butterfly-closeup.png'))
    page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;a.teleport(14*S,4.5*S);a.state.view=0;a.state.zoom=1;a.state.yaw=0;for(let i=0;i<90;i++)a.tick(1/60);a.render();}''')

    player = page.evaluate('''() => {
      const a=__papertrails,S=a.WORLD_SCALE,p=a.playerParts,r={walkHip:0,walkKnee:0,walkBounce:0,walkElbow:0,walkShoulderOut:0,runHip:0,runKnee:0,runBounce:0,runElbow:0,runLean:0,runBraid:0,opposition:0,armOpposition:0};
      a.teleport(14*S,4.5*S);a.state.yaw=0;a.keys.clear();for(let i=0;i<90;i++)a.tick(1/60);r.idle=a.state.player.pose;
      a.keys.add('KeyW');for(let i=0;i<36;i++){a.tick(1/60);r.walkHip=Math.max(r.walkHip,Math.abs(p.leftLeg.hip.rotation.x));r.walkKnee=Math.max(r.walkKnee,Math.abs(p.leftLeg.knee.rotation.x));r.walkBounce=Math.max(r.walkBounce,a.state.player.bounce);r.walkElbow=Math.max(r.walkElbow,Math.abs(p.leftArm.elbow.rotation.x));r.walkShoulderOut=Math.max(r.walkShoulderOut,Math.abs(p.leftArm.shoulder.rotation.z));r.opposition=Math.max(r.opposition,Math.abs(p.leftLeg.hip.rotation.x+p.rightLeg.hip.rotation.x));if(Math.abs(p.leftArm.shoulder.rotation.x)>.05&&Math.abs(p.rightArm.shoulder.rotation.x)>.05&&p.leftArm.shoulder.rotation.x*p.rightArm.shoulder.rotation.x>=0)r.armOpposition++;}r.walkPose=a.state.player.pose;
      a.keys.clear();for(let i=0;i<60;i++)a.tick(1/60);r.stopped=a.state.player.pose;r.settledMotion=a.state.player.motion;
      a.keys.add('KeyD');for(let i=0;i<30;i++)a.tick(1/60);r.eastHeading=a.state.player.heading;a.keys.clear();for(let i=0;i<60;i++)a.tick(1/60);
      a.teleport(14*S,4.5*S);a.state.yaw=0;a.state.walked=0;a.keys.clear();a.keys.add('KeyD');a.keys.add('ShiftLeft');for(let i=0;i<36;i++){a.tick(1/60);r.runHip=Math.max(r.runHip,Math.abs(p.leftLeg.hip.rotation.x));r.runKnee=Math.max(r.runKnee,Math.abs(p.leftLeg.knee.rotation.x),Math.abs(p.rightLeg.knee.rotation.x));r.runBounce=Math.max(r.runBounce,a.state.player.bounce);r.runElbow=Math.max(r.runElbow,Math.abs(p.leftArm.elbow.rotation.x));r.runLean=Math.max(r.runLean,Math.abs(p.upperBody.rotation.x));r.runBraid=Math.max(r.runBraid,Math.abs(p.braids[0].rotation.z));}r.runPose=a.state.player.pose;r.running=a.state.player.running;r.runBlend=a.state.player.runBlend;r.cape=Math.abs(p.capeRig.rotation.x);r.braid=r.runBraid;return r;
    }''')
    check('Walk alternates opposing arms and legs with natural elbow bend', player['idle'] == 'idle' and player['walkPose'] == 'walk' and player['walkHip'] > .3 and player['walkKnee'] > .2 and player['opposition'] < .0001 and player['armOpposition'] == 0 and player['walkElbow'] > .25 and player['walkShoulderOut'] >= .029, player)
    check('Running pose blends into bent elbows, forward lean and wide stride', player['runPose'] == 'run' and player['running'] and player['runBlend'] > .9 and player['runHip'] > player['walkHip'] * 1.4 and player['runKnee'] > player['walkKnee'] * 1.2 and player['runElbow'] > player['walkElbow'] * 1.5 and player['runLean'] > .16 and player['runBounce'] > player['walkBounce'] * 1.5 and player['cape'] > .15 and player['braid'] > .05, player)
    check('Player turns toward travel and settles when stopped', abs(player['eastHeading'] - 1.5707963267948966) < .05 and player['stopped'] == 'idle' and player['settledMotion'] < .01, player)
    page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;a.teleport(14*S,4.5*S);a.state.yaw=.55;a.state.view=2;a.state.zoom=.82;a.keys.clear();for(let i=0;i<120;i++)a.tick(1/60);a.keys.add('KeyD');a.keys.add('ShiftLeft');for(let i=0;i<12;i++)a.tick(1/60);a.render();}''')
    page.screenshot(path=str(PREVIEWS / '09-player-run.png'))
    page.evaluate('''() => {const a=__papertrails;a.keys.clear();a.state.view=0;a.state.zoom=1;for(let i=0;i<120;i++)a.tick(1/60);}''')

    speeds = {}
    for mode, modifier in [('normal', None), ('run', 'Shift'), ('slow', 'Control')]:
        page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;a.teleport(14*S,4.5*S);a.state.yaw=0;a.keys.clear();}''')
        if modifier:
            page.keyboard.down(modifier)
        page.keyboard.down('w')
        start = page.evaluate('__papertrails.hero.position.z')
        page.evaluate('''() => {for(let i=0;i<30;i++)__papertrails.tick(1/60);}''')
        end = page.evaluate('__papertrails.hero.position.z')
        page.keyboard.up('w')
        if modifier:
            page.keyboard.up(modifier)
        speeds[mode] = start - end
    check('WASD and Shift/Ctrl speeds', speeds['run'] > speeds['normal'] > speeds['slow'] > 0, speeds)
    arrow = page.evaluate('__papertrails.hero.position.x')
    page.keyboard.down('ArrowRight')
    page.evaluate('''() => {for(let i=0;i<12;i++)__papertrails.tick(1/60);}''')
    page.keyboard.up('ArrowRight')
    check('Arrow keys move', page.evaluate('__papertrails.hero.position.x') > arrow)
    page.keyboard.down('w')
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    check('Lost focus clears held keys', page.evaluate('__papertrails.keys.size') == 0)
    page.keyboard.up('w')

    routes = page.evaluate('''() => {
      const a=__papertrails,S=a.WORLD_SCALE,start={x:-20*S,z:11.5*S},end={x:-28*S,z:36*S};
      const route=a.route(start,end);let water=false,blocked=false;const all=[start,...route];
      for(let i=1;i<all.length;i++){const p=all[i-1],q=all[i],n=Math.ceil(Math.hypot(q.x-p.x,q.z-p.z)*20);for(let j=0;j<=n;j++){const x=p.x+(q.x-p.x)*j/n,z=p.z+(q.z-p.z)*j/n;water ||= a.isLake(x,z);blocked ||= !a.clearAt(x,z);}}
      return {startClear:a.clearAt(start.x,start.z),endClear:a.clearAt(end.x,end.z),route,water,blocked};
    }''')
    check('A* detours around actual lake shoreline', routes['startClear'] and routes['endClear'] and len(routes['route']) > 1 and not routes['water'] and not routes['blocked'], routes)
    bridge_walk = page.evaluate('''() => {
      const a=__papertrails,S=a.WORLD_SCALE,npcs=[...a.farmers,...a.dogs].map(npc=>({npc,wait:npc.wait,tx:npc.tx,tz:npc.tz,moving:npc.moving}));
      npcs.forEach(({npc})=>Object.assign(npc,{wait:1e9,tx:npc.x,tz:npc.z,moving:false}));
      a.teleport(-22.2*S,19*S);const ok=a.setRoute(-22.5*S,29*S);
      for(let i=0;i<1200&&a.state.path.length;i++)a.tick(1/60);
      npcs.forEach(({npc,wait,tx,tz,moving})=>Object.assign(npc,{wait,tx,tz,moving}));
      return {ok,bridgeClear:a.clearAt(-21.3*S,25*S),x:a.wrap(a.hero.position.x),z:a.wrap(a.hero.position.z),S,left:a.state.path.length};
    }''')
    check('Spring stone bridge is passable and A* walks smoothly across it', bridge_walk['bridgeClear'] and bridge_walk['ok'] and bridge_walk['left'] == 0 and abs(bridge_walk['x'] + 22.5 * bridge_walk['S']) < .25 and abs(bridge_walk['z'] - 29 * bridge_walk['S']) < .25, bridge_walk)
    travel = page.evaluate('''() => {
      const a=__papertrails,S=a.WORLD_SCALE,npcs=[...a.farmers,...a.dogs].map(npc=>({npc,wait:npc.wait,tx:npc.tx,tz:npc.tz,moving:npc.moving}));
      npcs.forEach(({npc})=>Object.assign(npc,{wait:1e9,tx:npc.x,tz:npc.z,moving:false}));
      a.teleport(-20*S,11.5*S);const ok=a.setRoute(-28*S,36*S);
      for(let i=0;i<2400&&a.state.path.length;i++)a.tick(1/60);
      npcs.forEach(({npc,wait,tx,tz,moving})=>Object.assign(npc,{wait,tx,tz,moving}));
      return {ok,x:a.hero.position.x,z:a.hero.position.z,S,left:a.state.path.length};
    }''')
    check('Full lake detour reaches destination', travel['ok'] and travel['left'] == 0 and abs(page.evaluate('__papertrails.wrap(__papertrails.hero.position.x)') + 28 * travel['S']) < .25 and abs(page.evaluate('__papertrails.wrap(__papertrails.hero.position.z)') - 36 * travel['S']) < .25, travel)
    lake = page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;return {isWater:a.isLake(-31*S,20*S),route:a.setRoute(-31*S,20*S),teleport:a.teleport(-31*S,20*S),iceWalkable:a.clearAt(19*S,-39*S)};}''')
    check('Lake clicks and teleports rejected while winter ice ponds remain clear', lake['isWater'] and not lake['route'] and not lake['teleport'] and lake['iceWalkable'], lake)

    page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;a.teleport(14*S,4.5*S);a.state.yaw=0;}''')
    target = page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;return a.project(10*S,4*S);}''')
    page.mouse.click(target['x'], target['y'])
    check('Actual ground click starts walking', page.evaluate('__papertrails.state.path.length') > 0)
    page.evaluate('''() => {for(let i=0;i<240;i++)__papertrails.tick(1/60);}''')
    check('Ground click reaches selected point', abs(page.evaluate('__papertrails.wrap(__papertrails.hero.position.x) - 10 * __papertrails.WORLD_SCALE')) < .4)
    page.mouse.move(500, 400)
    page.mouse.down()
    page.mouse.move(620, 400, steps=8)
    page.mouse.up()
    check('Dragging orbits view without walking', abs(page.evaluate('__papertrails.state.yaw')) > .2)
    page.mouse.wheel(0, -160)
    page.wait_for_function('__papertrails.state.zoom < 1')
    check('Scroll changes camera distance', page.evaluate('__papertrails.state.zoom') < 1)

    page.keyboard.press('Tab')
    check('Tab opens map', page.locator('#map-dialog').evaluate('(d)=>d.open'))
    box = page.locator('#minimap').bounding_box()
    page.mouse.click(box['x'] + 14 / 90 * box['width'], box['y'] + 65 / 90 * box['height'])
    check('Map refuses a lake teleport', page.locator('#map-dialog').evaluate('(d)=>d.open'))
    page.mouse.click(box['x'] + 67 / 90 * box['width'], box['y'] + 9 / 90 * box['height'])
    check('Map click teleports to winter and closes', not page.locator('#map-dialog').evaluate('(d)=>d.open') and abs(page.evaluate('__papertrails.wrap(__papertrails.hero.position.x) - 22 * __papertrails.WORLD_SCALE')) < .45 and abs(page.evaluate('__papertrails.wrap(__papertrails.hero.position.z) + 36 * __papertrails.WORLD_SCALE')) < .45)
    page.evaluate('''() => {const a=__papertrails;Object.assign(a.state.sleigh,{phase:'waiting',progress:0,triggers:0});a.cutouts.find(m=>m.name==='winter_buildings_03').visible=false;}''')
    check('Sleigh waits when player is far from road', page.evaluate('__papertrails.state.sleigh.phase') == 'waiting')
    page.keyboard.press('Tab')
    page.screenshot(path=str(PREVIEWS / '02-map.png'))
    page.keyboard.press('Escape')
    check('Escape closes map', not page.locator('#map-dialog').evaluate('(d)=>d.open'))

    page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;a.state.yaw=0;a.state.zoom=1;a.teleport(20*S,-22*S);a.tick(1/60);}''')
    check('Butterflies rest during the snowy season', page.evaluate('__papertrails.butterflies.every(b=>!b.group.visible&&!b.shadow.visible)'))
    check('Sleigh triggers only near snow road', page.evaluate('__papertrails.state.sleigh.phase') == 'running')
    page.evaluate('''() => {const a=__papertrails;for(let i=0;i<200;i++)a.tick(1/60);a.render();}''')
    page.screenshot(path=str(PREVIEWS / '03-winter-day.png'))
    page.keyboard.press('n')
    mid = page.evaluate('''() => {for(let i=0;i<30;i++)__papertrails.tick(1/60);return __papertrails.state.night;}''')
    check('Night changes smoothly, not instantly', 0 < mid < 1, mid)
    page.evaluate('''() => {for(let i=0;i<360;i++)__papertrails.tick(1/60);__papertrails.render();}''')
    check('All farm windows light up', page.evaluate('__papertrails.glows.every(m=>m.emissiveIntensity>1.8)'))
    page.screenshot(path=str(PREVIEWS / '04-winter-night.png'))
    for i, name in [(1, '05-follow-view.png'), (2, '06-low-view.png'), (0, '07-miniature-night.png')]:
        page.keyboard.press('v')
        page.evaluate('''() => {for(let i=0;i<160;i++)__papertrails.tick(1/60);__papertrails.render();}''')
        check(f'View cycles to {i}', page.evaluate('__papertrails.state.view') == i)
        page.screenshot(path=str(PREVIEWS / name))
    page.locator('#btn-music').click()
    check('Music starts from user gesture', page.evaluate('__papertrails.getStats().audioState') == 'running' and page.evaluate('__papertrails.state.music'))
    page.keyboard.press('m')
    check('M stops music', not page.evaluate('__papertrails.state.music'))
    page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;a.teleport(14*S,4.5*S);for(let i=0;i<1800;i++)a.tick(1/60);}''')
    check('Sleigh completes after player leaves', page.evaluate('__papertrails.state.sleigh.phase') == 'done')
    sleigh = page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE,s=a.cutouts.find(m=>m.name==='winter_buildings_03'),before=s.position.toArray();a.teleport(10*S,-35*S);for(let i=0;i<1800;i++)a.tick(1/60);return {before,after:s.position.toArray(),...a.state.sleigh,visible:s.visible};}''')
    check('Sleigh stays at endpoint and never repeats', sleigh['triggers'] == 1 and sleigh['phase'] == 'done' and sleigh['visible'] and abs(page.evaluate(f'__papertrails.wrap({sleigh["before"][0]})') - page.evaluate(f'__papertrails.wrap({sleigh["after"][0]})')) < .001 and abs(page.evaluate(f'__papertrails.wrap({sleigh["before"][2]})') - page.evaluate(f'__papertrails.wrap({sleigh["after"][2]})')) < .001, sleigh)
    seasonal_sleigh = page.evaluate('''() => {
      const a=__papertrails,S=a.WORLD_SCALE,s=a.cutouts.find(m=>m.name==='winter_buildings_03');
      return Object.fromEntries([['spring',-30,30],['summer',20,15],['autumn',-24,-24],['winter',20,-24]].map(([season,px,pz])=>{px*=S;pz*=S;a.hero.position.set(px,a.heightAt(px,pz),pz);a.tick(1/60);return [season,s.visible];}));
    }''')
    check('Completed sleigh appears only in winter', seasonal_sleigh == {'spring':False,'summer':False,'autumn':False,'winter':True}, seasonal_sleigh)
    dogs = page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;a.hero.position.set(20*S,a.heightAt(20*S,15*S),15*S);for(let i=0;i<180;i++)a.tick(1/60);const before=a.dogs.map(d=>[d.x,d.z]),frames=new Set(),actions=new Set();for(let i=0;i<480;i++){a.tick(1/60);for(const d of a.dogs){frames.add(d.frameName);actions.add(d.actionName);}}for(const d of a.dogs)for(let i=0;i<180;i++){a.hero.position.set(d.x+1,a.heightAt(d.x+1,d.z),d.z);a.tick(1/60);frames.add(d.frameName);actions.add(d.actionName);}return {count:a.dogs.length,visible:a.dogs.filter(d=>d.group.visible).length,moved:a.dogs.map((d,i)=>Math.hypot(d.x-before[i][0],d.z-before[i][1])),frames:[...frames],actions:[...actions],z:a.dogs.map(d=>d.z)};}''')
    check('Both dogs rest, walk and run locally with articulated rigs in summer pasture', dogs['count'] == 2 and dogs['visible'] == 2 and all(0 < d < 12 for d in dogs['moved']) and dogs['frames'] == ['rigged'] and {'rest','walk','run'}.issubset(set(dogs['actions'])) and dogs['z'][0] > 0 and dogs['z'][1] > 0, dogs)
    bouquet_capture = page.evaluate('''() => {const a=__papertrails,f=a.springFlowerInstances.find(f=>f.layer===0&&a.getSeasonWeights(f.x,f.z).spring>.9&&a.springTrees.some(t=>{const d=Math.hypot(a.wrapDelta(t.x-f.x),a.wrapDelta(t.z-f.z));return d>4&&d<9;}))||a.springFlowerInstances.find(f=>f.layer===0&&a.getSeasonWeights(f.x,f.z).spring>.9);a.hero.position.set(f.x,a.heightAt(f.x,f.z),f.z);a.state.night=0;a.state.nightTarget=0;a.keys.clear();for(let i=0;i<180;i++)a.tick(1/60);const tree=a.springTrees.reduce((best,t)=>{const d=Math.hypot(a.wrapDelta(t.x-f.x),a.wrapDelta(t.z-f.z));return !best||d<best.d?{...t,d}:best;},null);let tx=f.x,tz=f.z,dx=1,dz=0;if(tree){const vx=a.wrapDelta(f.x-tree.x),vz=a.wrapDelta(f.z-tree.z),len=Math.hypot(vx,vz)||1;dx=vx/len;dz=vz/len;tx=f.x+a.wrapDelta(tree.x-f.x)*.25;tz=f.z+a.wrapDelta(tree.z-f.z)*.25;}const ty=a.heightAt(tx,tz)+1.2,cx=tx+dx*9-dz*2.5,cz=tz+dz*9+dx*2.5,cy=a.heightAt(cx,cz)+7.5;a.playerRig.visible=false;a.camera.fov=42;a.camera.updateProjectionMatrix();a.camera.position.set(cx,cy,cz);a.camera.lookAt(tx,ty,tz);a.camera.updateMatrixWorld(true);a.render();return document.querySelector('canvas').toDataURL('image/png');}''')
    save_canvas_capture(page, '38-spring-bouquet-closeup.png', bouquet_capture)
    page.evaluate('()=>{__papertrails.playerRig.visible=true;}')
    for kind, px, pz, filename in [('fox',20,15,'32-fox-closeup.png'),('squirrel',20,-25,'33-squirrel-closeup.png'),('dog',20,15,'34-dog-closeup.png')]:
        page.evaluate('''([kind,px,pz])=>{const a=__papertrails,S=a.WORLD_SCALE;a.teleport(px*S,pz*S);a.state.night=0;a.state.view=2;for(let i=0;i<180;i++)a.tick(1/60);a.__captureRender=a.render;a.render=()=>{};const item=kind==='dog'?a.dogs[0]:a.wanderers.find(w=>w.kind===kind);item.wait=30;item.moving=false;item.group.rotation.y=0;a.playerRig.visible=false;a.wanderers.forEach(w=>w.group.visible=w===item);a.dogs.forEach(d=>d.group.visible=d===item);a.scene.updateMatrixWorld(true);const target=item.group.position.clone();target.y=a.heightAt(item.x,item.z)+item.height*.48;if(kind==='fox')a.cutouts.forEach(m=>{if(Math.hypot(m.position.x-target.x,m.position.z-target.z)<3.4)m.visible=false;});a.camera.fov=38;a.camera.updateProjectionMatrix();a.camera.position.set(target.x+1.5,target.y+.9,target.z+3.2);a.camera.lookAt(target);a.camera.updateMatrixWorld(true);a.renderer.render(a.scene,a.camera);}''',[kind,px,pz])
        page.screenshot(path=str(PREVIEWS / filename))
        page.evaluate('''()=>{__papertrails.render=__papertrails.__captureRender;}''')
    page.evaluate('''()=>{__papertrails.playerRig.visible=true;}''')
    page.keyboard.press('n')
    page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;a.hero.position.set(-14*S,a.heightAt(-14*S,-25*S),-25*S);a.state.view=0;for(let i=0;i<400;i++)a.tick(1/60);a.render();}''')
    page.set_viewport_size({'width': 390, 'height': 844})
    page.evaluate('''() => {for(let i=0;i<200;i++)__papertrails.tick(1/60);__papertrails.render();}''')
    page.screenshot(path=str(PREVIEWS / '08-mobile.png'))
    check('Mobile toolbar fits viewport', page.locator('.toolbar').bounding_box()['width'] < 390)
    mobile_canvas = page.evaluate('''() => {const c=document.querySelector('canvas'),r=c.getBoundingClientRect();return {body:document.body.scrollWidth,rect:[r.x,r.y,r.width,r.height],buffer:[c.width,c.height]};}''')
    check('Mobile canvas fills the viewport without overflow', mobile_canvas['body'] == 390 and mobile_canvas['rect'] == [0,0,390,844] and mobile_canvas['buffer'][0] > 0 and mobile_canvas['buffer'][1] > 0, mobile_canvas)
    mobile_frame = page.evaluate('''() => {const a=__papertrails;const p=a.hero.position.clone();p.y+=1;p.applyMatrix4(a.camera.matrixWorldInverse);return {heroInFrame:Math.abs(p.x/p.z)<Math.tan(a.camera.fov*Math.PI/360)*a.camera.aspect,pitch:Math.atan2(a.camera.position.y-a.hero.position.y,Math.hypot(a.camera.position.x-a.hero.position.x,a.camera.position.z-a.hero.position.z))*180/Math.PI};}''')
    check('Portrait framing keeps the walker visible', mobile_frame['heroInFrame'], mobile_frame)
    page.evaluate('''() => {const a=__papertrails,S=a.WORLD_SCALE;a.teleport(-22.5*S,29*S);a.state.view=0;a.state.zoom=1;a.state.yaw=0;a.state.night=0;a.state.nightTarget=0;a.keys.clear();for(let i=0;i<200;i++)a.tick(1/60);window.requestAnimationFrame=()=>0;a.render();document.querySelectorAll('body > :not(canvas)').forEach(e=>e.style.visibility='hidden');}''')
    page.screenshot(path=str(PREVIEWS / '31-mobile-spring-rain.png'))
    mobile_spring = page.evaluate('''() => {const a=__papertrails,s=a.getStats();return {season:s.season,rain:s.rainCount,flowers:s.springFlowers,trees:s.springTrees};}''')
    check('Mobile spring scene retains rain, dense flowers and trees', mobile_spring['season'] == 'spring' and mobile_spring['rain'] == 320 and mobile_spring['flowers'] == 864 and mobile_spring['trees'] >= 18, mobile_spring)
    page.evaluate('''() => {const a=__papertrails,f=a.springFlowerInstances.filter(f=>f.layer===0&&a.getSeasonWeights(f.x,f.z).spring>.9).reduce((best,item)=>item.height>best.height?item:best);a.hero.position.set(f.x,a.heightAt(f.x,f.z),f.z);a.state.night=0;a.state.nightTarget=0;a.keys.clear();for(let i=0;i<180;i++)a.tick(1/60);const ty=a.heightAt(f.x,f.z)+1.1,cx=f.x+6.5,cz=f.z+9,cy=a.heightAt(cx,cz)+8.5;a.playerRig.visible=false;a.camera.fov=48;a.camera.updateProjectionMatrix();a.camera.position.set(cx,cy,cz);a.camera.lookAt(f.x,ty,f.z);a.camera.updateMatrixWorld(true);a.render();}''')
    page.screenshot(path=str(PREVIEWS / '39-mobile-spring-bouquet.png'))
    page.evaluate('()=>{__papertrails.playerRig.visible=true;}')
    for kind, px, pz, filename in [('fox',20,15,'35-mobile-summer-fox.png'),('squirrel',20,-25,'36-mobile-winter-squirrel.png'),('dog',20,15,'37-mobile-autumn-dog.png')]:
        page.evaluate('''([kind,px,pz])=>{const a=__papertrails,S=a.WORLD_SCALE;a.teleport(px*S,pz*S);a.state.night=0;a.state.view=2;for(let i=0;i<180;i++)a.tick(1/60);a.__captureRender=a.render;a.render=()=>{};const item=kind==='dog'?a.dogs[0]:a.wanderers.find(w=>w.kind===kind);item.wait=30;item.moving=false;item.group.rotation.y=0;a.playerRig.visible=false;a.wanderers.forEach(w=>w.group.visible=w===item);a.dogs.forEach(d=>d.group.visible=d===item);a.scene.updateMatrixWorld(true);const target=item.group.position.clone();target.y=a.heightAt(item.x,item.z)+item.height*.48;if(kind==='fox')a.cutouts.forEach(m=>{if(Math.hypot(m.position.x-target.x,m.position.z-target.z)<3.4)m.visible=false;});a.camera.fov=45;a.camera.updateProjectionMatrix();a.camera.position.set(target.x+1.7,target.y+1.1,target.z+4.3);a.camera.lookAt(target);a.camera.updateMatrixWorld(true);a.renderer.render(a.scene,a.camera);}''',[kind,px,pz])
        page.screenshot(path=str(PREVIEWS / filename))
        page.evaluate('''()=>{__papertrails.render=__papertrails.__captureRender;}''')
    page.evaluate('''()=>{__papertrails.playerRig.visible=true;}''')
    popup_test = page.evaluate('''() => {
      const a=__papertrails,card=a.cutouts.find(m=>m.name==='spring_manor_01'),mx=card.userData.localX,mz=card.userData.localZ;
      a.hero.position.set(mx,a.heightAt(mx,mz+42),mz+42);for(let i=0;i<60;i++)a.tick(1/60);
      const foldedPitch=card.rotation.x,foldedScaleY=card.scale.y;
      const carpet=a.seasonalProps.find(p=>p.season==='spring');
      if(carpet){carpet.__awakeU=0;carpet.__awakeWait=0;carpet.__awakeOpen=false;}
      for(let z=42;z>=22;z-=2){a.hero.position.set(mx,a.heightAt(mx,mz+z),mz+z);a.tick(1/60);}
      if(carpet){carpet.group.userData.localX=mx;carpet.group.userData.localZ=mz;}
      let maxOvershoot=-9,midTier2=0,midTier3=1;
      for(let i=0;i<110;i++){
        a.tick(1/60);
        maxOvershoot=Math.max(maxOvershoot,card.rotation.x-card.userData.baseTiltX);
        if(i===42){midTier2=card.userData.__popU;if(carpet)midTier3=carpet.__awakeU;}
      }
      const uprightPitch=Math.abs(card.rotation.x-card.userData.baseTiltX),uprightScaleY=card.scale.y,fullTier3=carpet?carpet.__awakeU:1;
      for(let z=22;z<=31;z+=2){a.hero.position.set(mx,a.heightAt(mx,mz+z),mz+z);a.tick(1/60);}
      for(let i=0;i<20;i++)a.tick(1/60);
      const rearKept=card.userData.__popU;
      return {foldedPitch,foldedScaleY,maxOvershoot,midTier2,midTier3,uprightPitch,uprightScaleY,fullTier3,rearKept};
    }''')
    check('Three-tier pop-up book unfolds standees with crease overshoot, delays tier-3 details and retains rear scenery', popup_test['foldedPitch']<-1.2 and popup_test['foldedScaleY']<.08 and popup_test['maxOvershoot']>.05 and popup_test['midTier2']>.55 and popup_test['midTier3']<.35 and popup_test['midTier2']>popup_test['midTier3']+.35 and popup_test['uprightPitch']<.08 and popup_test['uprightScaleY']>.98 and popup_test['fullTier3']>.92 and popup_test['rearKept']==1, popup_test)
    water_flow = page.evaluate('''() => {
      const a=__papertrails,u=a.groundSeasonUniforms,t0=u.uTime.value;
      for(let i=0;i<30;i++)a.tick(1/60);
      const t1=u.uTime.value,tex=u.uWaterTex.value,d=tex.image.data;
      let waterPx=0,shorePx=0,icePx=0,eddyPx=0;
      for(let i=0;i<d.length;i+=4){if(d[i]>128)waterPx++;if(d[i+1]>64)shorePx++;if(d[i+2]>128)icePx++;if(d[i+3]>128)eddyPx++;}
      return {t0,t1,advanced:t1>t0+.4,waterPx,shorePx,icePx,eddyPx,key:a.ground.material.customProgramCacheKey()};
    }''')
    check('Flowing water shader animates streams, shorelines, bridge eddies and winter ice without altering walkability', water_flow['advanced'] and water_flow['waterPx']>4000 and water_flow['shorePx']>500 and water_flow['icePx']>400 and water_flow['eddyPx']>200 and water_flow['key']=='paper-season-ground-v4', water_flow)
    xhs_ux = page.evaluate('''() => {
      const a=__papertrails,S=a.WORLD_SCALE;
      a.teleport(14*S,4.5*S);a.state.yaw=0;a.keys.clear();
      const sx0=a.hero.position.x,sz0=a.hero.position.z;
      a.setJoystick(0.28,0,true);
      for(let i=0;i<30;i++)a.tick(1/60);
      const slowMoved=Math.hypot(a.hero.position.x-sx0,a.hero.position.z-sz0),slowRunning=a.state.player.running;
      a.resetJoystick();for(let i=0;i<30;i++)a.tick(1/60);
      a.teleport(14*S,4.5*S);a.state.yaw=0;
      const x0=a.hero.position.x,z0=a.hero.position.z;
      a.setJoystick(0.95,0,true);
      for(let i=0;i<30;i++)a.tick(1/60);
      const joyMoved=Math.hypot(a.hero.position.x-x0,a.hero.position.z-z0),joyRunning=a.state.player.running;
      a.resetJoystick();for(let i=0;i<30;i++)a.tick(1/60);
      document.getElementById('btn-hide-ui').click();
      const pureOn=document.body.classList.contains('pure-mode');
      document.getElementById('pure-exit').click();
      const pureOff=!document.body.classList.contains('pure-mode');
      const seasons={};
      for(const s of ['spring','summer','autumn','winter']){a.jumpSeason(s);for(let i=0;i<60;i++)a.tick(1/60);seasons[s]=a.state.season;}
      const card=a.capturePostcard();
      return {joyVisible:getComputedStyle(document.getElementById('joystick')).display!=='none',noJournal:!document.getElementById('btn-journal')&&!document.getElementById('journal-dialog'),slowMoved,slowRunning,joyMoved,joyRunning,pureOn,pureOff,seasons,cardOk:card.startsWith('data:image/png;base64,')&&card.length>15000};
    }''')
    check('Mobile 360 virtual joystick, four-season quick dock, pure mode and 3:4 postcard export work cleanly without journal bloat', xhs_ux['joyVisible'] and xhs_ux['noJournal'] and 0.6<xhs_ux['slowMoved']<2.2 and not xhs_ux['slowRunning'] and xhs_ux['joyMoved']>xhs_ux['slowMoved']*1.8 and xhs_ux['joyRunning'] and xhs_ux['pureOn'] and xhs_ux['pureOff'] and xhs_ux['seasons']=={'spring':'spring','summer':'summer','autumn':'autumn','winter':'winter'} and xhs_ux['cardOk'], xhs_ux)
    fog_clarity = page.evaluate('''() => {
      const a=__papertrails;a.state.view=0;a.state.zoom=1;
      for(let i=0;i<60;i++)a.tick(1/60);
      const camDist=a.camera.position.distanceTo(a.hero.position);
      return {camDist,fogNear:a.scene.fog.near,fogFar:a.scene.fog.far,clearMargin:a.scene.fog.near-camDist};
    }''')
    check('Pop-up book view keeps fog pushed well behind the camera-to-valley viewing zone', fog_clarity['clearMargin']>45 and fog_clarity['fogFar']>fog_clarity['fogNear']+100, fog_clarity)
    mobile_audio = page.evaluate('''async () => {
      const a=__papertrails,bridge=a.ensureMediaBridge(),fb=a.ensureFallbackMelody();
      if(a.state.music)await a.toggleMusic();
      await a.toggleMusic();
      const onState={music:a.state.music,audioState:a.getStats().audioState,btnText:document.querySelector('#btn-music span')?.textContent,bridgeWav:bridge.src.startsWith('data:audio/wav;base64,'),playsInline:bridge.hasAttribute('playsinline'),fbWav:fb.src.startsWith('data:audio/wav;base64,')};
      await a.toggleMusic();
      return {...onState,offMusic:a.state.music,offBridgePaused:bridge.paused,offBtnText:document.querySelector('#btn-music span')?.textContent};
    }''')
    check('Mobile audio bridge, gesture unlock, warm music-box label and WAV fallback are valid', mobile_audio['music'] and mobile_audio['audioState']=='running' and mobile_audio['btnText']=='♪ 音乐' and mobile_audio['bridgeWav'] and mobile_audio['playsInline'] and mobile_audio['fbWav'] and (not mobile_audio['offMusic']) and mobile_audio['offBridgePaused'] and mobile_audio['offBtnText']=='音乐', mobile_audio)
    fast_boot = page.evaluate('''() => {
      const a=__papertrails,res=performance.getEntriesByType('resource').map(r=>r.name);
      const pngReqs=res.filter(u=>u.endsWith('.png')).length,packReqs=res.filter(u=>u.includes('pack_')).length;
      const allHydrated=Object.values(a.textures).every(t=>t.userData?.ready!==false&&(t.image?.width||0)>4);
      return {usedPackedBoot:a.usedPackedBoot,totalRes:res.length,pngReqs,packReqs,allHydrated,boundsCount:Object.keys(a.packManifest?.bounds||{}).length};
    }''')
    check('Two-stage WebP binary packs and precomputed alpha bounds eliminate 197-request PNG waterfall', fast_boot['usedPackedBoot'] and fast_boot['pngReqs']==0 and fast_boot['packReqs']==4 and fast_boot['totalRes']<=10 and fast_boot['allHydrated'] and fast_boot['boundsCount']>=60, fast_boot)
    page.set_viewport_size({'width': 1440, 'height': 900})
    splash_desk = page.evaluate('''() => {
      document.querySelectorAll('body > :not(canvas)').forEach(e=>e.style.visibility='');
      const a=__papertrails;a.openSplashCover();
      const c0=a.camera.position.clone();
      for(let i=0;i<60;i++)a.tick(1/60);
      a.render();
      const camCruise=a.camera.position.distanceTo(c0);
      const txt=document.documentElement.innerText;
      return {
        title:document.title,
        h2:document.querySelector('#loading h2')?.textContent,
        sub:document.querySelector('#loading .splash-sub')?.textContent,
        btn:document.getElementById('btn-enter')?.textContent,
        splashActive:a.state.splash&&!document.getElementById('loading').classList.contains('done'),
        season:a.state.season,
        camCruise,
        seasonControls:document.querySelectorAll('[data-season],#season-dock').length,
        hasBanned:/摩西|moses|grandma|四时纸境/i.test(txt+' '+document.title)
      };
    }''')
    page.screenshot(path=str(PREVIEWS / '00-splash-desktop.png'))
    page.set_viewport_size({'width': 390, 'height': 844})
    splash_mob = page.evaluate('''() => {
      const a=__papertrails;a.openSplashCover();for(let i=0;i<30;i++)a.tick(1/60);a.render();
      const fr=document.querySelector('.splash-frame').getBoundingClientRect(),bt=document.getElementById('btn-enter').getBoundingClientRect();
      return {frameIn:fr.left>=14&&fr.right<=376&&fr.top>=14&&fr.bottom<=830,btnIn:bt.left>40&&bt.right<350&&bt.bottom<820};
    }''')
    page.screenshot(path=str(PREVIEWS / '00-splash-mobile.png'))
    page.locator('#btn-enter').click()
    enter_anim = page.evaluate('''() => {
      const a=__papertrails;
      const nearBarn=a.cutouts.find(m=>m.name==='farmstead_01');
      const startPop=nearBarn?.userData.__popU??1,startCamDist=a.camera.position.distanceTo(a.hero.position);
      for(let i=0;i<90;i++)a.tick(1/60);
      a.render();
      const endPop=nearBarn?.userData.__popU??0,endCamDist=a.camera.position.distanceTo(a.hero.position);
      return {splashDone:!a.state.splash&&document.getElementById('loading').classList.contains('done'),season:a.state.season,startPop,endPop,startCamDist,endCamDist};
    }''')
    check('Minimalist Autumn splash cover ("纸境漫游" / "走进画里") removes season controls and Moses copy, cruises Autumn valley, and unfolds pop-up book on enter', splash_desk['title']=='纸境漫游' and splash_desk['h2']=='纸境漫游' and splash_desk['sub']=='走进一幅会呼吸的秋日油画' and splash_desk['btn']=='走进画里' and splash_desk['splashActive'] and splash_desk['season']=='autumn' and splash_desk['camCruise']>0.15 and splash_desk['seasonControls']==0 and (not splash_desk['hasBanned']) and splash_mob['frameIn'] and splash_mob['btnIn'] and enter_anim['splashDone'] and enter_anim['season']=='autumn' and enter_anim['startPop']<0.25 and enter_anim['endPop']>0.98 and enter_anim['endCamDist']<enter_anim['startCamDist'], {'desktop':splash_desk,'mobile':splash_mob,'enter':enter_anim})
    check('No browser JavaScript or shader errors', not errors, errors)
    check('No missing or failed network assets', not failed_requests, failed_requests)
    report = {'checks': checks, 'errors': errors, 'failed_requests': failed_requests, 'final': page.evaluate('__papertrails.getStats()')}
    (PREVIEWS / 'verification.json').write_text(json.dumps(report, indent=2, ensure_ascii=False))
    browser.close()
    print(f'PASSED {len(checks)} checks', flush=True)
