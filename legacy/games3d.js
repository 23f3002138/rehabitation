/* ============================================================
   games3d.js — 2.5D Three.js rendering for the Exercise Games.
   Drop-in visual upgrade: mounts a WebGL stage over #game-canvas
   and renders a low-poly 3D mannequin (driven by the joint stream)
   plus a themed 3D prop set per game, driven by the SAME engine
   state the 2D games use (s.p, s.angle, s.joints, s.reps).
   If Three.js or a game theme is missing, app.js falls back to 2D.
   ============================================================ */
(function () {
  const THEMES = {};   // gameId -> theme (filled at the bottom / by registerTheme)
  let R = null;        // renderer, scene, camera, etc.
  let active = false, curTheme = null, base = null;

  const BONES = [
    ["SpineBase","SpineMid"],["SpineMid","SpineShoulder"],["SpineShoulder","Neck"],["Neck","Head"],
    ["SpineShoulder","ShoulderLeft"],["ShoulderLeft","ElbowLeft"],["ElbowLeft","WristLeft"],
    ["SpineShoulder","ShoulderRight"],["ShoulderRight","ElbowRight"],["ElbowRight","WristRight"],
    ["SpineBase","HipLeft"],["HipLeft","KneeLeft"],["KneeLeft","AnkleLeft"],
    ["SpineBase","HipRight"],["HipRight","KneeRight"],["KneeRight","AnkleRight"],
  ];
  const SCALE = 1.6;

  function ready() { return typeof THREE !== "undefined"; }
  function has(id) { return ready() && !!THEMES[id]; }

  function ensureRenderer() {
    if (R) return R;
    const holder = document.getElementById("game-stage-wrap");
    const cv = document.createElement("canvas");
    cv.id = "game-canvas-3d";
    Object.assign(cv.style, { position: "absolute", inset: "0", width: "100%", height: "100%",
      borderRadius: "inherit", zIndex: "1" });
    holder.insertBefore(cv, holder.firstChild);

    const renderer = new THREE.WebGLRenderer({ canvas: cv, antialias: true });
    renderer.setPixelRatio(window.devicePixelRatio || 1);
    renderer.shadowMap.enabled = true;
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(50, 16 / 9, 0.1, 100);

    scene.add(new THREE.AmbientLight(0xffffff, 0.75));
    const sun = new THREE.DirectionalLight(0xffffff, 0.8);
    sun.position.set(2, 4, 3); sun.castShadow = true; scene.add(sun);

    const ground = new THREE.Mesh(
      new THREE.PlaneGeometry(20, 20),
      new THREE.MeshStandardMaterial({ color: 0x223055 }));
    ground.rotation.x = -Math.PI / 2; ground.position.y = -1.05; ground.receiveShadow = true;
    scene.add(ground);
    const grid = new THREE.GridHelper(20, 40, 0x39507f, 0x22314e); grid.position.y = -1.04; scene.add(grid);

    // shared mannequin
    const boneMat = new THREE.MeshStandardMaterial({ color: 0x9fd0ff });
    const bones = BONES.map(() => {
      const m = new THREE.Mesh(new THREE.CylinderGeometry(0.028, 0.028, 1, 10), boneMat);
      m.castShadow = true; scene.add(m); return m;
    });
    const jointMat = new THREE.MeshStandardMaterial({ color: 0xe6f0ff });
    const jointNames = ["SpineBase","SpineMid","SpineShoulder","Neck","ShoulderLeft","ElbowLeft","WristLeft",
      "ShoulderRight","ElbowRight","WristRight","HipLeft","KneeLeft","AnkleLeft","HipRight","KneeRight","AnkleRight"];
    const jointDots = {};
    jointNames.forEach(n => { const s = new THREE.Mesh(new THREE.SphereGeometry(0.05, 12, 12), jointMat); s.castShadow = true; scene.add(s); jointDots[n] = s; });
    const head = new THREE.Mesh(new THREE.SphereGeometry(0.11, 20, 20),
      new THREE.MeshStandardMaterial({ color: 0xffd9b0 }));
    head.castShadow = true; scene.add(head);

    R = { renderer, scene, camera, ground, grid, bones, jointDots, head, sun,
          mannequin: [head, ...bones, ...Object.values(jointDots)] };
    resize();
    window.addEventListener("resize", resize);
    return R;
  }

  function resize() {
    if (!R) return;
    const holder = document.getElementById("game-stage-wrap");
    const w = holder.clientWidth || 1280, h = holder.clientHeight || 720;
    R.renderer.setSize(w, h, false);
    R.camera.aspect = w / h; R.camera.updateProjectionMatrix();
  }

  function jvec(J, name) {
    const p = J && J[name]; if (!p || !base) return null;
    return new THREE.Vector3((p[0]-base[0])*SCALE, (p[1]-base[1])*SCALE, (p[2]-base[2])*SCALE);
  }
  function placeBone(mesh, a, b) {
    if (!a || !b) { mesh.visible = false; return; }
    mesh.visible = true;
    const mid = a.clone().add(b).multiplyScalar(0.5);
    mesh.position.copy(mid);
    const dir = b.clone().sub(a); const len = dir.length();
    mesh.scale.set(1, Math.max(len, 0.001), 1);
    mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.normalize());
  }

  function updateMannequin(J) {
    const anyBody = J && J.SpineBase;
    R.mannequin.forEach(m => (m.visible = !!anyBody));
    if (!anyBody) return;
    if (J.SpineBase) base = J.SpineBase;
    BONES.forEach(([a, b], i) => placeBone(R.bones[i], jvec(J, a), jvec(J, b)));
    for (const n in R.jointDots) { const v = jvec(J, n); if (v) { R.jointDots[n].visible = true; R.jointDots[n].position.copy(v); } else R.jointDots[n].visible = false; }
    const hd = jvec(J, "Head"); if (hd) { R.head.visible = true; R.head.position.copy(hd); } else R.head.visible = false;
  }

  function setCamera(plane) {
    const c = R.camera;
    if (plane && plane.indexOf("Side") === 0) { c.position.set(3.0, 0.4, 1.4); }
    else { c.position.set(0.2, 0.5, 3.4); }         // front (slightly angled = 2.5D)
    c.lookAt(0, 0.1, 0);
  }

  // ---- public API -------------------------------------------------
  const Games3D = {
    has,
    open(game) {
      if (!has(game.id)) return false;
      try { ensureRenderer(); } catch (e) { console.warn("3D unavailable, using 2D:", e); return false; }
      curTheme = THEMES[game.id];
      R.ground.material.color.set(curTheme.ground || 0x223055);
      R.scene.background = new THREE.Color(curTheme.bg || 0x0b1220);
      setCamera(game.plane);
      curTheme._props = curTheme.build(R.scene, THREE) || {};
      document.getElementById("game-canvas-3d").style.display = "block";
      const c2d = document.getElementById("game-canvas"); if (c2d) c2d.style.visibility = "hidden";
      active = true;
      resize();
      return true;
    },
    render(s, t) {
      if (!active || !R) return;
      updateMannequin(s.joints || {});
      try { curTheme.update(curTheme._props, s, t, THREE); } catch (e) {}
      R.renderer.render(R.scene, R.camera);
    },
    onRep(game, valid) {
      if (!active || !curTheme || !curTheme.onRep) return;
      try { curTheme.onRep(curTheme._props, R.scene, THREE, valid); } catch (e) {}
    },
    close() {
      if (!active) return;
      active = false;
      if (curTheme && curTheme._props && curTheme._props.dispose) curTheme._props.dispose(R.scene);
      const c3d = document.getElementById("game-canvas-3d"); if (c3d) c3d.style.display = "none";
      const c2d = document.getElementById("game-canvas"); if (c2d) c2d.style.visibility = "visible";
      curTheme = null;
    },
    _register(id, theme) { THEMES[id] = theme; },
    THREE_READY: ready,
  };
  window.Games3D = Games3D;
})();

/* ============================================================
   Per-game 2.5D themes. Each: build(scene,THREE)->props,
   update(props,s,t,THREE), onRep(props,scene,THREE,valid).
   Driven by s.p (0..1, or -1..1 for bidirectional) + s.joints.
   ============================================================ */
(function () {
  if (!window.Games3D) return;
  const reg = (id, theme) => window.Games3D._register(id, theme);
  const P = (x, y, z) => new THREE.Vector3(x, y, z);
  const mat = (c, e = 0x000000) => new THREE.MeshStandardMaterial({ color: c, emissive: e });
  const sph = (r, c, e) => new THREE.Mesh(new THREE.SphereGeometry(r, 16, 16), mat(c, e));
  const box = (w, h, d, c, e) => new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat(c, e));
  const cyl = (r, h, c, e) => new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, 14), mat(c, e));
  const tor = (r, t, c, e) => new THREE.Mesh(new THREE.TorusGeometry(r, t, 10, 22), mat(c, e));

  function fxInit(props) { props.fx = []; }
  function burst(props, scene, pos, color, n = 14) {
    for (let i = 0; i < n; i++) {
      const s = sph(0.03, color, color);
      s.position.copy(pos);
      const v = P((Math.random()-0.5)*0.06, Math.random()*0.06+0.02, (Math.random()-0.5)*0.06);
      scene.add(s); props.fx.push({ mesh: s, v, life: 30 });
    }
  }
  function fxStep(props, scene) {
    if (!props.fx) return;
    for (let i = props.fx.length - 1; i >= 0; i--) {
      const f = props.fx[i]; f.mesh.position.add(f.v); f.v.y -= 0.003;
      f.mesh.scale.multiplyScalar(0.94); f.life--;
      if (f.life <= 0) { scene.remove(f.mesh); props.fx.splice(i, 1); }
    }
  }
  const P01 = (s) => Math.max(0, Math.min(1, s.p == null ? 0 : (s.p < 0 ? -s.p : s.p)));
  const grp = (scene, ...items) => { const g = new THREE.Group(); items.forEach(i => g.add(i)); scene.add(g); return g; };

  // 1) APPLE — elbow flexion
  reg("apple", {
    bg: 0x0d1b12, ground: 0x1e3a24,
    build(scene) {
      const props = {}; fxInit(props);
      const trunk = cyl(0.08, 1.4, 0x7a4a24); trunk.position.set(1.2, 0.0, -0.2);
      const canopy = sph(0.55, 0x2f7d32); canopy.position.set(1.2, 0.75, -0.2);
      const basket = box(0.42, 0.3, 0.42, 0xb5793a); basket.position.set(1.2, -0.9, 0.3);
      props.held = sph(0.09, 0xff5b5b, 0x551010); props.held.visible = false; scene.add(props.held);
      props.canopy = canopy; props.basket = basket;
      grp(scene, trunk, canopy, basket);
      props.dispose = (sc) => { fxStep(props, sc); };
      return props;
    },
    update(props, s, t) {
      const p = P01(s);
      props.canopy.position.y = 0.75 + Math.sin(t / 700) * 0.03;
      const J = s.joints || {};
      const w = J.WristRight || J.WristLeft;
      props.held.visible = p > 0.8 && !!w;
      if (props.held.visible && w) props.held.position.set((w[0]) * 1.6, (w[1]) * 1.6 + 0.1, (w[2]) * 1.6);
      fxStep(props, props._scene || (props._scene = props.held.parent));
    },
    onRep(props, scene) {
      const from = props.held.visible ? props.held.position.clone() : props.canopy.position.clone();
      burst(props, scene, props.basket.position.clone(), 0xff5b5b, 16);
      props.held.visible = false;
    },
  });

  // 2) PEDAL — knee flexion
  reg("pedal", {
    bg: 0x101826, ground: 0x24314e,
    build(scene) {
      const props = {}; fxInit(props);
      props.wheel = grp(scene, tor(0.5, 0.06, 0xf4c430), box(0.9, 0.06, 0.06, 0xf4c430), box(0.06, 0.9, 0.06, 0xf4c430));
      props.wheel.position.set(1.1, -0.2, 0);
      props.bulbs = []; for (let i = 0; i < 6; i++) { const b = sph(0.09, 0x334155); b.position.set(0.4 + i * 0.28, 1.0, 0); scene.add(b); props.bulbs.push(b); }
      props.lit = 0;
      props.dispose = (sc) => fxStep(props, sc);
      return props;
    },
    update(props, s) { props.wheel.rotation.z = -P01(s) * 7; fxStep(props, props.wheel.parent); },
    onRep(props, scene) {
      if (props.lit < props.bulbs.length) { const b = props.bulbs[props.lit++]; b.material.color.set(0xfff3b0); b.material.emissive.set(0xffcc33); burst(props, scene, b.position.clone(), 0xffcc33, 10); }
    },
  });

  // 3) WINGS — shoulder abduction
  reg("wings", {
    bg: 0x0a1428, ground: 0x1b2f52,
    build(scene) {
      const props = {}; fxInit(props);
      props.rings = []; for (let i = 0; i < 4; i++) { const r = tor(0.28, 0.05, 0x4f9dff, 0x102a55); r.position.set(-1.1 + i * 0.7, 0.3 + (i % 2) * 0.5, -0.4); scene.add(r); props.rings.push(r); }
      props.dispose = (sc) => fxStep(props, sc);
      return props;
    },
    update(props, s, t) { const p = P01(s); props.rings.forEach((r, i) => { r.rotation.y = t / 600 + i; r.position.y = (0.3 + (i % 2) * 0.5) + Math.sin(t / 500 + i) * 0.05; r.scale.setScalar(1 + p * 0.1); }); fxStep(props, props.rings[0] && props.rings[0].parent); },
    onRep(props, scene) { const r = props.rings[Math.floor(Math.random() * props.rings.length)]; if (r) burst(props, scene, r.position.clone(), 0x4f9dff, 14); },
  });

  // 4) STEPS — hip flexion
  reg("steps", {
    bg: 0x0e1622, ground: 0x233149,
    build(scene) {
      const props = {}; fxInit(props);
      props.steps = []; for (let i = 0; i < 6; i++) { const st = box(0.5, 0.16, 0.5, 0x3b4b66); st.position.set(0.7 + i * 0.32, -0.9 + i * 0.22, -0.3); scene.add(st); props.steps.push(st); }
      const flag = box(0.05, 0.4, 0.05, 0xd44); flag.position.set(0.7 + 5 * 0.32, -0.9 + 5 * 0.22 + 0.3, -0.3); scene.add(flag);
      props.marker = sph(0.1, 0x4ade80, 0x145a2a); props.marker.position.copy(props.steps[0].position).add(P(0, 0.18, 0)); scene.add(props.marker);
      props.at = 0;
      props.dispose = (sc) => fxStep(props, sc);
      return props;
    },
    update(props, s) { const idx = Math.min(props.steps.length - 1, Math.floor(P01(s) * props.steps.length)); props.steps.forEach((st, i) => st.material.emissive.set(i === idx ? 0x2a6b3a : 0x000000)); fxStep(props, props.marker.parent); },
    onRep(props, scene) { props.at = Math.min(props.steps.length - 1, props.at + 1); props.marker.position.copy(props.steps[props.at].position).add(P(0, 0.18, 0)); burst(props, scene, props.marker.position.clone(), 0x4ade80, 12); },
  });

  // 5) WOODPECKER — neck flexion
  reg("soccer", {
    bg: 0x0d1710, ground: 0x24361f,
    build(scene) {
      const props = {}; fxInit(props);
      const trunk = cyl(0.14, 1.8, 0x6b4423); trunk.position.set(1.15, 0.0, -0.2);
      props.bird = grp(scene, sph(0.12, 0x2b2b2b), (() => { const bk = cyl(0.02, 0.16, 0xffa500); bk.rotation.z = Math.PI / 2; bk.position.x = 0.14; return bk; })());
      props.bird.position.set(0.95, 0.4, -0.2);
      grp(scene, trunk); props.holes = 0;
      props.dispose = (sc) => fxStep(props, sc);
      return props;
    },
    update(props, s) { props.bird.rotation.z = -P01(s) * 0.7; fxStep(props, props.bird.parent); },
    onRep(props, scene) { const h = sph(0.05, 0x201008); h.position.set(1.05, 0.2 + Math.random() * 0.6, -0.1); scene.add(h); burst(props, scene, h.position.clone(), 0x8a5a2a, 8); },
  });

  // 6) METRONOME — neck lateral flexion
  reg("metronome", {
    bg: 0x141020, ground: 0x2b2350,
    build(scene) {
      const props = {}; fxInit(props);
      const base = box(0.5, 0.16, 0.3, 0x5b4b8a); base.position.set(1.1, -0.9, 0);
      props.pend = grp(scene, (() => { const a = cyl(0.03, 1.0, 0xcbd5e1); a.position.y = 0.5; return a; })(), (() => { const b = sph(0.11, 0xffcc33, 0x7a5a10); b.position.y = 1.0; return b; })());
      props.pend.position.set(1.1, -0.82, 0);
      grp(scene, base);
      props.dispose = (sc) => fxStep(props, sc);
      return props;
    },
    update(props, s) { const d = (s.p == null ? 0 : s.p); props.pend.rotation.z = -d * 0.7; fxStep(props, props.pend.parent); },
    onRep(props, scene) { burst(props, scene, props.pend.position.clone().add(P(0, 1.0, 0)), 0xffcc33, 10); },
  });

  // 7) OWL — neck rotation
  reg("owl", {
    bg: 0x0b1020, ground: 0x1c2742,
    build(scene) {
      const props = {}; fxInit(props);
      props.owl = grp(scene, sph(0.28, 0x8a6a3a), (() => { const e1 = sph(0.07, 0xffffff); e1.position.set(-0.1, 0.08, 0.24); return e1; })(), (() => { const e2 = sph(0.07, 0xffffff); e2.position.set(0.1, 0.08, 0.24); return e2; })());
      props.owl.position.set(1.1, 0.5, 0);
      props.mice = []; for (let i = 0; i < 4; i++) { const m = sph(0.08, 0x9aa); m.position.set(i < 2 ? -1.4 : 1.6, 0.2 + (i % 2) * 0.5, -0.3); m.visible = false; scene.add(m); props.mice.push(m); }
      props.spotted = 0;
      props.dispose = (sc) => fxStep(props, sc);
      return props;
    },
    update(props, s) { const d = (s.p == null ? 0 : s.p); props.owl.rotation.y = d * 0.9; fxStep(props, props.owl.parent); },
    onRep(props, scene) { const m = props.mice[props.spotted % props.mice.length]; props.spotted++; m.visible = true; burst(props, scene, m.position.clone(), 0xffffff, 8); },
  });

  // 8) BALLOON — hand (free movement); pop balloons near a wrist
  reg("balloon", {
    bg: 0x0a1428, ground: 0x1b2f52,
    build(scene) {
      const props = {}; fxInit(props);
      props.balloons = [];
      const spawn = () => { const b = sph(0.16, [0xff5b6e, 0x4f9dff, 0x7CFC00, 0xffd24d][Math.floor(Math.random() * 4)]); b.position.set((Math.random() * 2 - 1) * 0.9, -1.0, 0.2 + Math.random() * 0.3); scene.add(b); props.balloons.push(b); };
      for (let i = 0; i < 5; i++) spawn();
      props.spawn = spawn;
      props.dispose = (sc) => { fxStep(props, sc); props.balloons.forEach(b => sc.remove(b)); };
      return props;
    },
    update(props, s, t) {
      const J = s.joints || {}; const hands = [J.WristRight, J.WristLeft].filter(Boolean).map(w => P(w[0] * 1.6, w[1] * 1.6, w[2] * 1.6));
      for (let i = props.balloons.length - 1; i >= 0; i--) {
        const b = props.balloons[i]; b.position.y += 0.006; b.position.x += Math.sin(t / 500 + i) * 0.0015;
        let popped = false;
        for (const h of hands) if (h.distanceTo(b.position) < 0.25) popped = true;
        if (popped || b.position.y > 1.4) { burst(props, b.parent, b.position.clone(), b.material.color.getHex(), 12); b.parent.remove(b); props.balloons.splice(i, 1); props.spawn(); }
      }
      fxStep(props, props.balloons[0] ? props.balloons[0].parent : null);
    },
    onRep() {},
  });

  // 9) GOALKEEPER — hand (free movement); block balls with wrists
  reg("goalie", {
    bg: 0x08160c, ground: 0x1c3a22,
    build(scene) {
      const props = {}; fxInit(props);
      const post = 0xffffff;
      grp(scene, (() => { const b = box(2.0, 0.06, 0.06, post); b.position.set(0, 0.9, -0.6); return b; })(),
                 (() => { const l = box(0.06, 2.0, 0.06, post); l.position.set(-1.0, -0.1, -0.6); return l; })(),
                 (() => { const r = box(0.06, 2.0, 0.06, post); r.position.set(1.0, -0.1, -0.6); return r; })());
      props.balls = [];
      const spawn = () => { const ball = sph(0.14, 0x111); ball.position.set((Math.random() * 2 - 1) * 0.8, (Math.random() * 1.2 - 0.4), 2.4); scene.add(ball); props.balls.push(ball); };
      for (let i = 0; i < 3; i++) spawn();
      props.spawn = spawn;
      props.dispose = (sc) => { fxStep(props, sc); props.balls.forEach(b => sc.remove(b)); };
      return props;
    },
    update(props, s) {
      const J = s.joints || {}; const hands = [J.WristRight, J.WristLeft].filter(Boolean).map(w => P(w[0] * 1.6, w[1] * 1.6, w[2] * 1.6));
      for (let i = props.balls.length - 1; i >= 0; i--) {
        const b = props.balls[i]; b.position.z -= 0.03;
        let saved = false; for (const h of hands) if (h.distanceTo(b.position) < 0.3) saved = true;
        if (saved) { burst(props, b.parent, b.position.clone(), 0x4f9dff, 12); b.parent.remove(b); props.balls.splice(i, 1); props.spawn(); }
        else if (b.position.z < -0.6) { b.parent.remove(b); props.balls.splice(i, 1); props.spawn(); }
      }
      fxStep(props, props.balls[0] ? props.balls[0].parent : null);
    },
    onRep() {},
  });
})();
