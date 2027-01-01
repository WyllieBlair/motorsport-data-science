// The parts of three.js that the race engineer page uses. To bundle them again after adding one, copy this file to a folder outside the repo and there:
//   npm install three@0.188.0 esbuild@0.25
//   npx esbuild three-entry.mjs --bundle --minify --format=esm --legal-comments=inline --outfile=three.min.js
// then put the result in docs/assets/three/.
export {
  BoxGeometry, BufferAttribute, BufferGeometry, Color, DataTexture, DataUtils, DirectionalLight, DynamicDrawUsage, EquirectangularReflectionMapping,
  Float32BufferAttribute, Fog, Group, HalfFloatType, HemisphereLight, InstancedMesh, LinearFilter, Matrix4, Mesh, MeshBasicMaterial, MeshLambertMaterial, MeshStandardMaterial, PCFShadowMap, PerspectiveCamera,
  Raycaster, Scene, SphereGeometry, Vector2, Vector3, WebGLRenderer, WebGLRenderTarget,
} from 'three';
