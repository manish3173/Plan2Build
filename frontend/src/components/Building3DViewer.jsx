"use client";

import {
  forwardRef,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef,
  useState,
} from "react";
import { Canvas, useThree } from "@react-three/fiber";
import { Edges, Grid, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import { GLTFExporter } from "three/examples/jsm/exporters/GLTFExporter.js";
import { OBJExporter } from "three/examples/jsm/exporters/OBJExporter.js";
import { downloadBlob, wallSolids } from "@/utils/geometry";

const WALL_COLOR = "#f5f5f5";
const WALL_SELECTED = "#e8e2d6";
const ROOM_COLOR = "#252d35";
const ROOM_SELECTED = "#1d4b45";
const ACCENT = "#5eead4";

function shapeForPolygon(points) {
  const shape = new THREE.Shape();
  points.forEach(([x, z], index) => {
    if (index === 0) shape.moveTo(x, -z);
    else shape.lineTo(x, -z);
  });
  shape.closePath();
  return shape;
}

function RoomFloor({ room, selected, hovered, onSelect, onHover }) {
  const geometry = useMemo(
    () => new THREE.ShapeGeometry(shapeForPolygon(room.polygon)),
    [room.polygon],
  );
  const color = selected ? ROOM_SELECTED : hovered ? "#1b2f2e" : ROOM_COLOR;
  return (
    <mesh
      geometry={geometry}
      rotation={[-Math.PI / 2, 0, 0]}
      position={[0, 0.015, 0]}
      receiveShadow
      onClick={(event) => {
        event.stopPropagation();
        onSelect({ type: "room", id: room.id });
      }}
      onPointerOver={(event) => {
        event.stopPropagation();
        onHover(room.id);
        document.body.style.cursor = "pointer";
      }}
      onPointerOut={() => {
        onHover(null);
        document.body.style.cursor = "default";
      }}
    >
      <meshStandardMaterial
        color={color}
        roughness={0.95}
        metalness={0}
        transparent={selected}
        opacity={selected ? 0.92 : 1}
        side={THREE.DoubleSide}
        polygonOffset
        polygonOffsetFactor={1}
      />
    </mesh>
  );
}

function WindowGlass({ opening, clippingPlanes }) {
  return (
    <mesh
      position={[
        opening.offset_m + opening.width_m / 2,
        opening.sill_m + opening.height_m / 2,
        0,
      ]}
    >
      <boxGeometry args={[opening.width_m, opening.height_m, 0.025]} />
      <meshPhysicalMaterial
        color="#9fd4e8"
        transparent
        opacity={0.32}
        roughness={0.12}
        metalness={0.1}
        clippingPlanes={clippingPlanes}
      />
    </mesh>
  );
}

function Wall({ wall, selected, onSelect, wireframe, clippingPlanes, showWindows }) {
  const angle = Math.atan2(
    wall.end[1] - wall.start[1],
    wall.end[0] - wall.start[0],
  );
  const solids = useMemo(() => wallSolids(wall), [wall]);
  const windows = wall.openings.filter((opening) => opening.type === "window");
  const [hovered, setHovered] = useState(false);

  return (
    <group
      position={[wall.start[0], 0, wall.start[1]]}
      rotation={[0, -angle, 0]}
    >
      {solids.map((solid, index) => (
        <mesh
          key={`${wall.id}-solid-${index}`}
          position={[
            solid.offset + solid.length / 2,
            solid.z0 + (solid.z1 - solid.z0) / 2,
            0,
          ]}
          castShadow
          receiveShadow
          onClick={(event) => {
            event.stopPropagation();
            onSelect({ type: "wall", id: wall.id });
          }}
          onPointerOver={(event) => {
            event.stopPropagation();
            setHovered(true);
            document.body.style.cursor = "pointer";
          }}
          onPointerOut={() => {
            setHovered(false);
            document.body.style.cursor = "default";
          }}
        >
          <boxGeometry
            args={[solid.length, solid.z1 - solid.z0, wall.thickness_m]}
          />
          <meshStandardMaterial
            color={selected ? WALL_SELECTED : hovered ? "#e8e2d6" : WALL_COLOR}
            roughness={0.88}
            metalness={0.02}
            wireframe={wireframe}
            clippingPlanes={clippingPlanes}
          />
          {!wireframe && (
            <Edges threshold={20} color="#2a2d33" opacity={0.5} transparent />
          )}
        </mesh>
      ))}
      {showWindows && windows.map((opening) => (
        <WindowGlass
          key={opening.id}
          opening={opening}
          clippingPlanes={clippingPlanes}
        />
      ))}
    </group>
  );
}

function makeLabelTexture(room, selected) {
  const scale = 2;
  const nameFont = 44 * scale;
  const areaFont = 33 * scale;
  const paddingX = 22 * scale;
  const paddingY = 14 * scale;
  const gap = 8 * scale;

  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d");
  const name = room.name;
  const area = `${room.area_m2.toFixed(1)} m²`;

  ctx.font = `600 ${nameFont}px ui-sans-serif, system-ui, -apple-system, sans-serif`;
  const nameWidth = ctx.measureText(name).width;
  ctx.font = `400 ${areaFont}px ui-sans-serif, system-ui, -apple-system, sans-serif`;
  const areaWidth = ctx.measureText(area).width;

  const contentWidth = Math.max(nameWidth, areaWidth);
  canvas.width = Math.ceil(contentWidth + paddingX * 2);
  canvas.height = Math.ceil(nameFont + areaFont + gap + paddingY * 2);

  // Reset state after resizing the canvas.
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const radius = 10 * scale;
  ctx.beginPath();
  ctx.roundRect(0, 0, canvas.width, canvas.height, radius);
  ctx.fillStyle = selected ? "rgba(94, 234, 212, 0.94)" : "rgba(8, 12, 14, 0.72)";
  ctx.fill();

  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  ctx.font = `600 ${nameFont}px ui-sans-serif, system-ui, -apple-system, sans-serif`;
  ctx.fillStyle = selected ? "#07110f" : "rgba(236, 242, 243, 0.96)";
  ctx.fillText(name, canvas.width / 2, paddingY);
  ctx.font = `400 ${areaFont}px ui-sans-serif, system-ui, -apple-system, sans-serif`;
  ctx.fillStyle = selected ? "rgba(7, 17, 15, 0.78)" : "rgba(148, 214, 204, 0.92)";
  ctx.fillText(area, canvas.width / 2, paddingY + nameFont + gap);

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  return { texture, aspect: canvas.width / canvas.height };
}

function RoomLabel({ room, selected, height }) {
  const { texture, aspect } = useMemo(
    () => makeLabelTexture(room, selected),
    [room, selected],
  );

  useEffect(() => () => texture.dispose(), [texture]);

  const labelHeight = 0.5;
  return (
    <sprite
      position={[room.centroid[0], height + 0.35, room.centroid[1]]}
      scale={[labelHeight * aspect, labelHeight, 1]}
      renderOrder={10}
      raycast={() => null}
    >
      <spriteMaterial
        map={texture}
        transparent
        depthWrite={false}
        depthTest={false}
        sizeAttenuation
        toneMapped={false}
      />
    </sprite>
  );
}

function Labels({ rooms, visible, selectedId, height }) {
  if (!visible) return null;
  return rooms.map((room) => (
    <RoomLabel
      key={room.id}
      room={room}
      selected={selectedId === room.id}
      height={height}
    />
  ));
}

function CameraRig({ preset, bounds, height, nonce }) {
  const { camera, controls, size } = useThree();

  useEffect(() => {
    if (!bounds) return;
    const cx = (bounds.min[0] + bounds.max[0]) / 2;
    const cz = (bounds.min[1] + bounds.max[1]) / 2;
    const targetY = Math.min(1.4, height / 2);

    // Fit the model's bounding sphere into the smaller field of view, so a
    // narrow viewport (drawer open) does not clip the building.
    const radius = Math.max(
      3,
      Math.hypot(bounds.width_m, bounds.depth_m, height) / 2,
    );
    const vFov = (camera.fov * Math.PI) / 180;
    const hFov = 2 * Math.atan(Math.tan(vFov / 2) * camera.aspect);
    const fitFov = Math.min(vFov, hFov);
    const distance = (radius / Math.sin(fitFov / 2)) * 1.08;

    let direction;
    switch (preset) {
      case "top":
        direction = [0, 1, 0.002];
        break;
      case "front":
        direction = [0, 0.42, 1];
        break;
      case "side":
        direction = [1, 0.42, 0];
        break;
      case "iso":
      default:
        direction = [1, 0.82, 1.15];
        break;
    }
    const length = Math.hypot(...direction);
    const position = [
      cx + (direction[0] / length) * distance,
      targetY + (direction[1] / length) * distance,
      cz + (direction[2] / length) * distance,
    ];

    camera.position.set(position[0], position[1], position[2]);
    camera.near = 0.1;
    camera.far = 1200;
    camera.updateProjectionMatrix();
    if (controls) {
      controls.target.set(cx, targetY, cz);
      controls.update();
    }
  }, [preset, bounds, camera, controls, height, nonce, size.width, size.height]);

  return null;
}

function Scene({
  geometry,
  selected,
  onSelect,
  layers,
  wireframe,
  section,
  preset,
  viewNonce,
  groupRef,
}) {
  const [hoveredRoom, setHoveredRoom] = useState(null);
  const sectionPlane = useMemo(
    () => new THREE.Plane(new THREE.Vector3(-1, 0, 0), 0),
    [],
  );
  const clippingPlanes = useMemo(
    () => (section.enabled ? [sectionPlane] : []),
    [section.enabled, sectionPlane],
  );

  useEffect(() => {
    sectionPlane.constant = section.value;
  }, [section.value, sectionPlane]);

  const selectedId = selected?.id ?? null;

  return (
    <>
      <color attach="background" args={["#0b0d10"]} />
      <fog attach="fog" args={["#0b0d10", 40, 140]} />
      <ambientLight intensity={0.85} />
      <hemisphereLight args={["#dfe9ff", "#20242b", 0.8]} />
      <directionalLight
        position={[14, 24, 10]}
        intensity={1.9}
        castShadow
        shadow-mapSize-width={2048}
        shadow-mapSize-height={2048}
        shadow-camera-left={-30}
        shadow-camera-right={30}
        shadow-camera-top={30}
        shadow-camera-bottom={-30}
        shadow-bias={-0.0004}
      />
      <directionalLight position={[-12, 10, -8]} intensity={0.35} color="#bcd4ff" />

      <Grid
        args={[80, 80]}
        cellSize={0.5}
        cellThickness={0.5}
        cellColor="#20252c"
        sectionSize={3}
        sectionThickness={1}
        sectionColor="#2f3742"
        fadeDistance={55}
        fadeStrength={1.4}
        infiniteGrid
        position={[0, -0.001, 0]}
      />

      <mesh
        rotation={[-Math.PI / 2, 0, 0]}
        position={[0, -0.03, 0]}
        receiveShadow
        onClick={() => onSelect(null)}
      >
        <planeGeometry args={[400, 400]} />
        <meshStandardMaterial color="#0d0f12" roughness={1} />
      </mesh>

      <group ref={groupRef}>
        {layers.floors &&
          geometry.slabs.map((slab, index) => (
            <mesh
              key={`slab-${index}`}
              rotation={[-Math.PI / 2, 0, 0]}
              position={[0, -0.004, 0]}
              receiveShadow
            >
              <shapeGeometry args={[shapeForPolygon(slab)]} />
              <meshStandardMaterial
                color="#151a20"
                roughness={0.98}
                side={THREE.DoubleSide}
              />
            </mesh>
          ))}

        {layers.floors &&
          geometry.rooms.map((room) => (
            <RoomFloor
              key={room.id}
              room={room}
              selected={selectedId === room.id}
              hovered={hoveredRoom === room.id}
              onSelect={onSelect}
              onHover={setHoveredRoom}
            />
          ))}

        {layers.walls &&
          geometry.walls.map((wall) => (
            <Wall
              key={wall.id}
              wall={wall}
              selected={selectedId === wall.id}
              onSelect={onSelect}
              wireframe={wireframe}
              clippingPlanes={clippingPlanes}
              showWindows={layers.windows}
            />
          ))}

        {layers.ceilings &&
          geometry.slabs.map((slab, index) => (
            <mesh
              key={`ceiling-${index}`}
              rotation={[-Math.PI / 2, 0, 0]}
              position={[0, geometry.wall_height_m, 0]}
            >
              <shapeGeometry args={[shapeForPolygon(slab)]} />
              <meshStandardMaterial
                color="#cfd6de"
                roughness={0.9}
                transparent
                opacity={0.22}
                side={THREE.DoubleSide}
                clippingPlanes={clippingPlanes}
              />
            </mesh>
          ))}
      </group>

      <Labels
        rooms={geometry.rooms}
        visible={layers.labels}
        selectedId={selectedId}
        height={geometry.wall_height_m}
      />

      <OrbitControls
        makeDefault
        enableDamping
        dampingFactor={0.09}
        minDistance={2}
        maxDistance={220}
        maxPolarAngle={Math.PI * 0.495}
      />
      <CameraRig
        preset={preset}
        bounds={geometry.bounds}
        height={geometry.wall_height_m}
        nonce={viewNonce}
      />
    </>
  );
}

const Building3DViewer = forwardRef(function Building3DViewer(
  { geometry, selected, onSelect, layers, wireframe, section, preset, viewNonce, onError },
  ref,
) {
  const groupRef = useRef(null);

  function cloneForExport() {
    if (!groupRef.current) throw new Error("3D model is not ready yet");
    // Edge overlays are line primitives; remove them so mesh exports stay clean.
    const clone = groupRef.current.clone(true);
    clone.traverse((object) => {
      if (object.isLine || object.isLineSegments) object.visible = false;
    });
    return clone;
  }

  useImperativeHandle(
    ref,
    () => ({
      async exportGLB() {
        return new Promise((resolve, reject) => {
          new GLTFExporter().parse(
            cloneForExport(),
            (result) => {
              const blob = new Blob([result], { type: "model/gltf-binary" });
              downloadBlob(blob, "plan2build-model.glb");
              resolve();
            },
            (error) => reject(error),
            { binary: true, onlyVisible: true },
          );
        });
      },
      exportOBJ() {
        const text = new OBJExporter().parse(cloneForExport());
        downloadBlob(new Blob([text], { type: "text/plain" }), "plan2build-model.obj");
      },
    }),
    [],
  );

  return (
    <Canvas
      shadows
      dpr={[1, 2]}
      camera={{ position: [14, 12, 16], fov: 45, near: 0.1, far: 800 }}
      gl={{ antialias: true }}
      onCreated={({ gl }) => {
        gl.localClippingEnabled = true;
      }}
      onError={(error) => onError?.(error)}
    >
      <Scene
        geometry={geometry}
        selected={selected}
        onSelect={onSelect}
        layers={layers}
        wireframe={wireframe}
        section={section}
        preset={preset}
        viewNonce={viewNonce}
        groupRef={groupRef}
      />
    </Canvas>
  );
});

export default Building3DViewer;
