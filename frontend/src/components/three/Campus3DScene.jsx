import React, { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

const BUILDING_CENTERS = {
  B01: { x: -16.5, z: 0, label: "B01 · Academic Block" },
  B02: { x: 0, z: -2.5, label: "B02 · Engineering Block" },
  B03: { x: 16.5, z: 0, label: "B03 · Labs & Seminar" },
};

export const CAMERA_PRESETS = {
  campus: { pos: [0, 22, 34], target: [0, 3.5, -1] },
  B01: { pos: [-26, 12, 16], target: [-16.5, 3.5, 0] },
  B02: { pos: [0, 12, 16], target: [0, 3.5, -2.5] },
  B03: { pos: [26, 12, 16], target: [16.5, 3.5, 0] },
  top: { pos: [0, 40, 6], target: [0, 0, -1] },
};

const MAX_DOTS = 2600;

function computeRoomPlacements(rooms) {
  const byBuilding = { B01: [], B02: [], B03: [] };
  rooms.forEach((r, idx) => {
    const bucket = byBuilding[r.b] || byBuilding.B01;
    bucket.push({ ...r, idx });
  });

  const placements = new Array(rooms.length);
  Object.entries(byBuilding).forEach(([bId, bRooms]) => {
    const center = BUILDING_CENTERS[bId] || { x: 0, z: 0 };
    bRooms.forEach((r, localIdx) => {
      const floor = Math.floor(localIdx / 6); // 3 floors: 0, 1, 2
      const slotOnFloor = localIdx % 6;
      const col = slotOnFloor % 2; // 2 wings
      const row = Math.floor(slotOnFloor / 2); // 3 rows deep
      const x = center.x + (col === 0 ? -2.3 : 2.3);
      const y = 1.45 + floor * 3.1;
      const z = center.z + (row - 1) * 3.5;
      const w = r.t === "seminar_hall" ? 3.8 : 3.3;
      const h = 2.25;
      const d = 2.75;
      placements[r.idx] = { ...r, floor, x, y, z, w, h, d };
    });
  });
  return placements;
}

function makeTextSprite(text, bgColor = "#eaf7f0", borderColor = "#22c55e", textColor = "#133a2b") {
  const canvas = document.createElement("canvas");
  canvas.width = 460;
  canvas.height = 96;
  const ctx = canvas.getContext("2d");

  ctx.fillStyle = bgColor;
  ctx.strokeStyle = borderColor;
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.roundRect(8, 8, canvas.width - 16, canvas.height - 16, 26);
  ctx.fill();
  ctx.stroke();

  ctx.fillStyle = textColor;
  ctx.font = "bold 30px Inter, system-ui, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, canvas.width / 2, canvas.height / 2);

  const texture = new THREE.CanvasTexture(canvas);
  const material = new THREE.SpriteMaterial({ map: texture, transparent: true });
  const sprite = new THREE.Sprite(material);
  sprite.scale.set(8.6, 1.8, 1);
  return sprite;
}

export default function Campus3DScene({
  rooms = [],
  slotData = null,
  selectedRoomId = null,
  onSelectRoom,
  cameraPreset = "campus",
  showDots = true,
  highlightAnomalies = true,
  previewOptimized = false,
}) {
  const containerRef = useRef(null);
  const [hoveredInfo, setHoveredInfo] = useState(null);

  const placements = useMemo(() => computeRoomPlacements(rooms), [rooms]);

  // Refs shared with the animation loop
  const sceneObjectsRef = useRef({
    roomMeshes: [],
    roomEdges: [],
    dotMesh: null,
    dotSeeds: [],
    activeDots: 0,
    cameraTween: null,
    camera: null,
    controls: null,
    anomalyPulseMeshes: [],
  });

  // 1. Initialize Three.js Scene once per room topology
  useEffect(() => {
    const container = containerRef.current;
    if (!container || !placements.length) return;

    const width = container.clientWidth || 900;
    const height = container.clientHeight || 540;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#eef8f2");
    scene.fog = new THREE.Fog("#eef8f2", 52, 115);

    const camera = new THREE.PerspectiveCamera(46, width / height, 0.1, 200);
    camera.position.set(...CAMERA_PRESETS.campus.pos);

    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.07;
    controls.maxPolarAngle = Math.PI / 2.06;
    controls.minDistance = 8;
    controls.maxDistance = 72;
    controls.target.set(...CAMERA_PRESETS.campus.target);
    controls.update();

    // Lighting — soft natural daylight for calm light-green look
    const hemi = new THREE.HemisphereLight("#ffffff", "#bfe6cf", 1.15);
    scene.add(hemi);

    const sun = new THREE.DirectionalLight("#fffdf5", 1.05);
    sun.position.set(24, 38, 22);
    sun.castShadow = true;
    sun.shadow.mapSize.width = 1024;
    sun.shadow.mapSize.height = 1024;
    sun.shadow.camera.near = 5;
    sun.shadow.camera.far = 90;
    const d = 32;
    sun.shadow.camera.left = -d;
    sun.shadow.camera.right = d;
    sun.shadow.camera.top = d;
    sun.shadow.camera.bottom = -d;
    scene.add(sun);

    // Landscaped Campus Ground Plane + Grid
    const groundGeo = new THREE.PlaneGeometry(96, 68);
    const groundMat = new THREE.MeshStandardMaterial({ color: "#dff2e7", roughness: 0.92 });
    const ground = new THREE.Mesh(groundGeo, groundMat);
    ground.rotation.x = -Math.PI / 2;
    ground.receiveShadow = true;
    scene.add(ground);

    const grid = new THREE.GridHelper(84, 42, "#a7dfc0", "#cdebd9");
    grid.position.y = 0.02;
    scene.add(grid);

    // Campus Walkways connecting B01 - B02 - B03
    const walkwayMat = new THREE.MeshStandardMaterial({ color: "#f6fbf8", roughness: 0.85 });
    const mainWalk = new THREE.Mesh(new THREE.BoxGeometry(44, 0.05, 3.2), walkwayMat);
    mainWalk.position.set(0, 0.03, 7.2);
    mainWalk.receiveShadow = true;
    scene.add(mainWalk);

    // Subtle decorative stylized campus trees
    const trunkMat = new THREE.MeshStandardMaterial({ color: "#7c6a55" });
    const leafMat = new THREE.MeshStandardMaterial({ color: "#4ade80", roughness: 0.8 });
    const treeCoords = [
      [-24, 6.5], [-9.2, 5.2], [9.2, 5.2], [24, 6.5],
      [-23, -7], [-8.5, -8.5], [8.5, -8.5], [23, -7],
    ];
    treeCoords.forEach(([tx, tz]) => {
      const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.22, 1.1, 6), trunkMat);
      trunk.position.set(tx, 0.55, tz);
      trunk.castShadow = true;
      const crown = new THREE.Mesh(new THREE.ConeGeometry(0.95, 2.3, 7), leafMat);
      crown.position.set(tx, 2.0, tz);
      crown.castShadow = true;
      scene.add(trunk, crown);
    });

    // Building Base Plinths + Floor Slabs + Floating Labels
    Object.entries(BUILDING_CENTERS).forEach(([bId, info]) => {
      const base = new THREE.Mesh(
        new THREE.BoxGeometry(10.6, 0.28, 12.6),
        new THREE.MeshStandardMaterial({ color: "#ccead9", roughness: 0.8 })
      );
      base.position.set(info.x, 0.14, info.z);
      base.receiveShadow = true;
      scene.add(base);

      // Floor dividers for 3 floors
      for (let f = 0; f < 3; f += 1) {
        const slab = new THREE.Mesh(
          new THREE.BoxGeometry(9.6, 0.1, 11.4),
          new THREE.MeshStandardMaterial({
            color: "#e8f7ee",
            transparent: true,
            opacity: 0.65,
          })
        );
        slab.position.set(info.x, 0.29 + f * 3.1, info.z);
        scene.add(slab);
      }

      const sprite = makeTextSprite(info.label);
      sprite.position.set(info.x, 11.2, info.z);
      scene.add(sprite);
    });

    // Create 50 Room Meshes + Crisp Outlines
    const roomMeshes = [];
    const roomEdges = [];
    placements.forEach((p) => {
      const geo = new THREE.BoxGeometry(p.w, p.h, p.d);
      const mat = new THREE.MeshPhysicalMaterial({
        color: "#cbd5e1",
        transparent: true,
        opacity: 0.42,
        roughness: 0.25,
        metalness: 0.05,
        depthWrite: false,
      });
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.set(p.x, p.y, p.z);
      mesh.userData = { roomIndex: p.idx, roomId: p.id };
      scene.add(mesh);
      roomMeshes.push(mesh);

      const edgesGeo = new THREE.EdgesGeometry(geo);
      const edgesMat = new THREE.LineBasicMaterial({ color: "#4d7c66", transparent: true, opacity: 0.65 });
      const line = new THREE.LineSegments(edgesGeo, edgesMat);
      line.position.copy(mesh.position);
      scene.add(line);
      roomEdges.push(line);
    });

    // InstancedMesh for Anonymous Student Occupancy Dots
    const dotGeo = new THREE.SphereGeometry(0.115, 10, 10);
    const dotMat = new THREE.MeshStandardMaterial({
      color: "#065f46",
      emissive: "#10b981",
      emissiveIntensity: 0.55,
      roughness: 0.3,
    });
    const dotMesh = new THREE.InstancedMesh(dotGeo, dotMat, MAX_DOTS);
    dotMesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    dotMesh.count = 0;
    dotMesh.frustumCulled = false;
    scene.add(dotMesh);

    sceneObjectsRef.current = {
      roomMeshes,
      roomEdges,
      dotMesh,
      dotSeeds: [],
      activeDots: 0,
      cameraTween: null,
      camera,
      controls,
      anomalyPulseMeshes: [],
    };

    // Cancel camera tween if user starts dragging
    const stopTween = () => {
      sceneObjectsRef.current.cameraTween = null;
    };
    controls.addEventListener("start", stopTween);

    // Raycasting for Hover + Click Room Selection
    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    let pointerDownPos = null;

    const getHitRoom = (clientX, clientY) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(roomMeshes, false);
      return hits.length ? hits[0].object.userData : null;
    };

    const onPointerMove = (e) => {
      const hit = getHitRoom(e.clientX, e.clientY);
      renderer.domElement.style.cursor = hit ? "pointer" : "grab";
      if (hit) {
        setHoveredInfo({
          roomIndex: hit.roomIndex,
          roomId: hit.roomId,
          x: e.clientX,
          y: e.clientY,
        });
      } else {
        setHoveredInfo(null);
      }
    };

    const onPointerDown = (e) => {
      pointerDownPos = { x: e.clientX, y: e.clientY };
    };

    const onPointerUp = (e) => {
      if (!pointerDownPos) return;
      const dist = Math.hypot(e.clientX - pointerDownPos.x, e.clientY - pointerDownPos.y);
      pointerDownPos = null;
      if (dist < 6) {
        const hit = getHitRoom(e.clientX, e.clientY);
        if (hit && onSelectRoom) {
          onSelectRoom(hit.roomId);
        }
      }
    };

    renderer.domElement.addEventListener("pointermove", onPointerMove);
    renderer.domElement.addEventListener("pointerdown", onPointerDown);
    renderer.domElement.addEventListener("pointerup", onPointerUp);

    // Resize observer
    const resizeObs = new ResizeObserver(() => {
      if (!container) return;
      const nw = container.clientWidth || 900;
      const nh = container.clientHeight || 540;
      camera.aspect = nw / nh;
      camera.updateProjectionMatrix();
      renderer.setSize(nw, nh);
    });
    resizeObs.observe(container);

    // Animation loop (60 FPS dot micro-movement + anomaly pulse + smooth camera preset)
    const dummy = new THREE.Object3D();
    let frameId = 0;
    const clock = new THREE.Clock();

    const animate = () => {
      frameId = requestAnimationFrame(animate);
      const elapsed = clock.getElapsedTime();
      const state = sceneObjectsRef.current;

      // Smooth camera preset transition
      if (state.cameraTween) {
        const { targetPos, targetLook } = state.cameraTween;
        camera.position.lerp(targetPos, 0.08);
        controls.target.lerp(targetLook, 0.08);
        if (camera.position.distanceTo(targetPos) < 0.15) {
          state.cameraTween = null;
        }
      }

      // Gentle breathing animation on active student dots inside their room bounds
      if (state.dotMesh && state.activeDots > 0) {
        for (let i = 0; i < state.activeDots; i += 1) {
          const seed = state.dotSeeds[i];
          const swayX = Math.sin(elapsed * 1.4 + seed.phase) * 0.055;
          const swayZ = Math.cos(elapsed * 1.15 + seed.phase) * 0.055;
          const bobY = Math.abs(Math.sin(elapsed * 2.2 + seed.phase)) * 0.05;
          dummy.position.set(seed.x + swayX, seed.y + bobY, seed.z + swayZ);
          dummy.scale.setScalar(1);
          dummy.updateMatrix();
          state.dotMesh.setMatrixAt(i, dummy.matrix);
        }
        state.dotMesh.instanceMatrix.needsUpdate = true;
      }

      // Subtle glow pulse on waste anomaly rooms
      if (state.anomalyPulseMeshes.length) {
        const pulse = 0.25 + 0.18 * Math.sin(elapsed * 3.2);
        state.anomalyPulseMeshes.forEach((m) => {
          m.material.emissiveIntensity = pulse;
        });
      }

      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    return () => {
      cancelAnimationFrame(frameId);
      resizeObs.disconnect();
      controls.removeEventListener("start", stopTween);
      renderer.domElement.removeEventListener("pointermove", onPointerMove);
      renderer.domElement.removeEventListener("pointerdown", onPointerDown);
      renderer.domElement.removeEventListener("pointerup", onPointerUp);
      controls.dispose();
      renderer.dispose();
    };
  }, [placements, onSelectRoom]);

  // 2. Camera Preset Updates
  useEffect(() => {
    const preset = CAMERA_PRESETS[cameraPreset];
    if (!preset || !sceneObjectsRef.current.camera) return;
    sceneObjectsRef.current.cameraTween = {
      targetPos: new THREE.Vector3(...preset.pos),
      targetLook: new THREE.Vector3(...preset.target),
    };
  }, [cameraPreset]);

  // 3. Update Room Colors + Student Dots when Dataset Slot / Toggles Change
  useEffect(() => {
    const state = sceneObjectsRef.current;
    if (!state.roomMeshes.length || !slotData) return;

    const pulseList = [];
    const seeds = [];
    let dotCount = 0;

    placements.forEach((p, idx) => {
      const tuple = slotData.r?.[idx];
      const mesh = state.roomMeshes[idx];
      const edge = state.roomEdges[idx];
      if (!mesh || !tuple) return;

      // tuple = [occ, exp_occ, sched, obs, norm, anom, anom_type, temp_in, ac_on]
      const [occ, , sched, obs, norm, anom] = tuple;
      const isSelected = p.id === selectedRoomId;
      const excess = Math.max(0, obs - norm);
      const isWaste = anom === 1 || excess > 0.25;
      const cutByOptimizer = previewOptimized && isWaste && occ === 0 && sched === 0;

      if (cutByOptimizer) {
        mesh.material.color.set("#a7f3d0");
        mesh.material.emissive.set("#10b981");
        mesh.material.emissiveIntensity = 0.14;
        mesh.material.opacity = 0.48;
      } else if (highlightAnomalies && isWaste) {
        mesh.material.color.set("#fbbf24");
        mesh.material.emissive.set("#d97706");
        mesh.material.emissiveIntensity = 0.3;
        mesh.material.opacity = 0.68;
        pulseList.push(mesh);
      } else if (sched === 1 || occ > 0) {
        mesh.material.color.set("#4ade80");
        mesh.material.emissive.set("#16a34a");
        mesh.material.emissiveIntensity = 0.16;
        mesh.material.opacity = 0.48;
      } else {
        mesh.material.color.set("#cbd5e1");
        mesh.material.emissive.set("#000000");
        mesh.material.emissiveIntensity = 0;
        mesh.material.opacity = 0.24;
      }

      if (isSelected) {
        edge.material.color.set("#052e16");
        edge.material.opacity = 1.0;
        mesh.material.opacity = Math.max(mesh.material.opacity, 0.72);
      } else if (highlightAnomalies && isWaste && !cutByOptimizer) {
        edge.material.color.set("#b45309");
        edge.material.opacity = 0.95;
      } else {
        edge.material.color.set("#4d7c66");
        edge.material.opacity = 0.5;
      }

      // Populate anonymous aggregate student dots inside the room's floor grid
      if (showDots && occ > 0 && dotCount < MAX_DOTS) {
        const countForRoom = Math.min(occ, MAX_DOTS - dotCount);
        const cols = Math.ceil(Math.sqrt(countForRoom * (p.w / p.d)));
        const rows = Math.ceil(countForRoom / Math.max(1, cols));
        const usableW = p.w * 0.76;
        const usableD = p.d * 0.76;

        for (let k = 0; k < countForRoom; k += 1) {
          const gx = k % cols;
          const gz = Math.floor(k / cols);
          const normX = cols > 1 ? gx / (cols - 1) - 0.5 : 0;
          const normZ = rows > 1 ? gz / (rows - 1) - 0.5 : 0;
          // Deterministic slight offset per seat
          const jitterX = (((idx * 31 + k * 17) % 10) / 10 - 0.5) * 0.14;
          const jitterZ = (((idx * 19 + k * 23) % 10) / 10 - 0.5) * 0.14;

          seeds.push({
            x: p.x + normX * usableW + jitterX,
            y: p.y - p.h / 2 + 0.2,
            z: p.z + normZ * usableD + jitterZ,
            phase: (idx * 0.7 + k * 0.45) % (Math.PI * 2),
          });
          dotCount += 1;
        }
      }
    });

    state.anomalyPulseMeshes = pulseList;
    state.dotSeeds = seeds;
    state.activeDots = dotCount;
    if (state.dotMesh) {
      state.dotMesh.count = dotCount;
      state.dotMesh.instanceMatrix.needsUpdate = true;
    }
  }, [placements, slotData, selectedRoomId, showDots, highlightAnomalies, previewOptimized]);

  const hoveredRoom = hoveredInfo !== null ? rooms[hoveredInfo.roomIndex] : null;
  const hoveredTuple = hoveredInfo !== null ? slotData?.r?.[hoveredInfo.roomIndex] : null;

  return (
    <div style={{ position: "relative", width: "100%", height: "540px", borderRadius: "14px", overflow: "hidden", border: "1px solid #9dd8b8" }}>
      <div ref={containerRef} style={{ width: "100%", height: "100%" }} />

      {/* Legend Overlay */}
      <div
        style={{
          position: "absolute",
          top: "12px",
          left: "12px",
          background: "rgba(255, 255, 255, 0.9)",
          border: "1px solid #9dd8b8",
          borderRadius: "12px",
          padding: "10px 12px",
          fontSize: "0.76rem",
          color: "#133a2b",
          display: "flex",
          flexDirection: "column",
          gap: "5px",
          backdropFilter: "blur(4px)",
          pointerEvents: "none",
        }}
      >
        <div style={{ fontWeight: 700 }}>3D Twin Legend (Click any room)</div>
        <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
          <span style={{ width: 10, height: 10, borderRadius: "50%", background: "#065f46", border: "2px solid #10b981" }} />
          <span>Anonymous Student Dot (1 dot = 1 occupant)</span>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
          <span style={{ width: 12, height: 10, borderRadius: 3, background: "#4ade80" }} />
          <span>Active Scheduled Class (Normal)</span>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
          <span style={{ width: 12, height: 10, borderRadius: 3, background: "#fbbf24" }} />
          <span>Anomaly / Avoidable Excess Waste</span>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
          <span style={{ width: 12, height: 10, borderRadius: 3, background: "#cbd5e1" }} />
          <span>Empty / Idle Off</span>
        </div>
      </div>

      {/* Hover Tooltip */}
      {hoveredRoom && hoveredTuple && (
        <div
          style={{
            position: "fixed",
            left: hoveredInfo.x + 14,
            top: hoveredInfo.y - 12,
            background: "#ffffff",
            border: "1.5px solid #22c55e",
            borderRadius: "10px",
            padding: "8px 11px",
            fontSize: "0.78rem",
            color: "#133a2b",
            boxShadow: "0 8px 20px rgba(19,58,43,0.16)",
            pointerEvents: "none",
            zIndex: 100,
          }}
        >
          <div style={{ fontWeight: 700 }}>
            {hoveredRoom.id} · {hoveredRoom.b} ({hoveredRoom.t})
          </div>
          <div>
            Occupants: <strong>{hoveredTuple[0]}</strong> / {hoveredRoom.cap} · Indoor:{" "}
            {hoveredTuple[7]}°C
          </div>
          <div>
            Observed: <strong>{hoveredTuple[3]} kWh</strong> (Normal: {hoveredTuple[4]} kWh)
          </div>
        </div>
      )}
    </div>
  );
}
