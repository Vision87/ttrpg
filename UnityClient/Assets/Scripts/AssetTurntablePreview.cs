using System.Collections.Generic;
using UnityEngine;

public class AssetTurntablePreview : MonoBehaviour
{
    private Camera previewCamera;
    private RenderTexture previewTexture;
    private GameObject previewRoot;
    private Transform turntablePivot;
    private GameObject currentMeshObj;
    private Light previewLight;

    public int textureWidth = 512;
    public int textureHeight = 512;
    public float rotationSpeed = 0.5f;
    public float zoomSpeed = 0.5f;

    private float currentYaw = 210f;
    private float currentPitch = 15f;
    private float cameraDistance = 3.0f;
    private const float MinDistance = 0.4f;
    private const float MaxDistance = 20.0f;
    private Vector3 cameraTarget = Vector3.zero;

    private bool isInitialized = false;

    public RenderTexture PreviewTexture => previewTexture;

    private void Awake()
    {
        Initialize();
    }

    public void Initialize()
    {
        if (isInitialized) return;

        previewRoot = new GameObject("AssetTurntable_PreviewRoot");
        previewRoot.transform.position = new Vector3(2000f, 2500f, 2000f);

        var pivotObj = new GameObject("AssetTurntable_Pivot");
        pivotObj.transform.SetParent(previewRoot.transform, false);
        turntablePivot = pivotObj.transform;
        turntablePivot.localRotation = Quaternion.Euler(currentPitch, currentYaw, 0);

        var camObj = new GameObject("AssetTurntable_Camera");
        camObj.transform.SetParent(previewRoot.transform, false);
        previewCamera = camObj.AddComponent<Camera>();
        previewCamera.clearFlags = CameraClearFlags.SolidColor;
        previewCamera.backgroundColor = new Color(0.10f, 0.12f, 0.16f, 1.0f);
        previewCamera.fieldOfView = 35f;
        previewCamera.nearClipPlane = 0.05f;
        previewCamera.farClipPlane = 50f;
        UpdateCameraTransform();

        var lightObj = new GameObject("AssetTurntable_Light");
        lightObj.transform.SetParent(previewRoot.transform, false);
        previewLight = lightObj.AddComponent<Light>();
        previewLight.type = LightType.Directional;
        previewLight.color = new Color(1.0f, 0.98f, 0.95f);
        previewLight.intensity = 1.15f;
        lightObj.transform.localRotation = Quaternion.Euler(40f, 35f, 0);

        if (SystemInfo.supportsRenderTextures)
        {
            previewTexture = new RenderTexture(textureWidth, textureHeight, 16, RenderTextureFormat.ARGB32)
            {
                name = "AssetTurntable_RT",
                filterMode = FilterMode.Bilinear
            };
            previewTexture.Create();
            previewCamera.targetTexture = previewTexture;
        }

        isInitialized = true;
    }

    private void UpdateCameraTransform()
    {
        if (previewCamera == null) return;
        previewCamera.transform.localPosition = cameraTarget + Vector3.back * cameraDistance;
        previewCamera.transform.LookAt(previewRoot.transform.TransformPoint(cameraTarget));
    }

    public void DisplayMesh(ProceduralMeshDto meshDto, string propName)
    {
        if (!isInitialized) Initialize();

        if (currentMeshObj != null)
        {
            Destroy(currentMeshObj);
            currentMeshObj = null;
        }

        if (meshDto == null || meshDto.vertices == null || meshDto.vertices.Length == 0)
        {
            return;
        }

        currentMeshObj = new GameObject(string.IsNullOrEmpty(propName) ? "PreviewProp" : propName);
        currentMeshObj.transform.SetParent(turntablePivot, false);
        currentMeshObj.transform.localPosition = Vector3.zero;

        var mf = currentMeshObj.AddComponent<MeshFilter>();
        var mr = currentMeshObj.AddComponent<MeshRenderer>();

        // Standard and the legacy fallback shaders can be stripped from WebGL builds.
        // Reuse the bundled shader that is already referenced by the character preview.
        Shader shader = Resources.Load<Shader>("LowPolyPalette")
            ?? Shader.Find("UniversalRPG/LowPolyPalette")
            ?? Shader.Find("Standard")
            ?? Shader.Find("Mobile/Diffuse")
            ?? Shader.Find("Diffuse");
        if (shader == null)
        {
            Debug.LogError("No compatible shader is available for the procedural asset preview");
            Destroy(currentMeshObj);
            currentMeshObj = null;
            return;
        }

        var colors = new List<Color>();
        bool hasMaterials = meshDto.materials != null && meshDto.materials.Length > 0
            && meshDto.triangle_materials != null && meshDto.triangle_materials.Length == (meshDto.triangles != null ? meshDto.triangles.Length / 3 : 0);

        if (hasMaterials)
        {
            foreach (string hex in meshDto.materials)
            {
                Color parsed = Color.gray;
                if (!string.IsNullOrEmpty(hex))
                {
                    string cleanHex = hex.StartsWith("#") ? hex : "#" + hex;
                    ColorUtility.TryParseHtmlString(cleanHex, out parsed);
                }
                colors.Add(parsed);
            }
        }
        else
        {
            Color baseColor = Color.gray;
            if (!string.IsNullOrEmpty(meshDto.color))
            {
                string cleanHex = meshDto.color.StartsWith("#") ? meshDto.color : "#" + meshDto.color;
                ColorUtility.TryParseHtmlString(cleanHex, out baseColor);
            }
            colors.Add(baseColor);
        }

        Mesh mesh = new Mesh { name = "AssetPreviewMesh", vertices = meshDto.vertices };
        mesh.subMeshCount = colors.Count;
        var submeshes = new List<int>[colors.Count];
        for (int i = 0; i < submeshes.Length; i++)
        {
            submeshes[i] = new List<int>();
        }

        if (meshDto.triangles != null)
        {
            for (int i = 0; i < meshDto.triangles.Length; i += 3)
            {
                int matIndex = (hasMaterials && i / 3 < meshDto.triangle_materials.Length)
                    ? Mathf.Clamp(meshDto.triangle_materials[i / 3], 0, colors.Count - 1)
                    : 0;
                submeshes[matIndex].Add(meshDto.triangles[i]);
                submeshes[matIndex].Add(meshDto.triangles[i + 1]);
                submeshes[matIndex].Add(meshDto.triangles[i + 2]);
            }
        }

        for (int i = 0; i < submeshes.Length; i++)
        {
            mesh.SetTriangles(submeshes[i], i);
        }
        mesh.RecalculateNormals();
        mesh.RecalculateBounds();
        mf.sharedMesh = mesh;

        var materials = new Material[colors.Count];
        for (int i = 0; i < materials.Length; i++)
        {
            materials[i] = new Material(shader) { color = colors[i] };
        }
        mr.materials = materials;

        FitCameraToMesh(mr);
    }

    private void FitCameraToMesh(Renderer targetRenderer)
    {
        if (targetRenderer == null || previewCamera == null || previewRoot == null) return;

        Bounds bounds = targetRenderer.bounds;
        cameraTarget = previewRoot.transform.InverseTransformPoint(bounds.center);

        float verticalHalfFov = previewCamera.fieldOfView * Mathf.Deg2Rad * 0.5f;
        float horizontalHalfFov = Mathf.Atan(Mathf.Tan(verticalHalfFov) * previewCamera.aspect);
        float effectiveHalfFov = Mathf.Min(verticalHalfFov, horizontalHalfFov);

        float fitDistance = bounds.extents.magnitude / Mathf.Sin(effectiveHalfFov) * 1.3f;
        cameraDistance = Mathf.Clamp(fitDistance, MinDistance, MaxDistance);
        UpdateCameraTransform();
    }

    public void OnDrag(Vector2 delta)
    {
        currentYaw += delta.x * rotationSpeed;
        currentPitch = Mathf.Clamp(currentPitch - delta.y * rotationSpeed, -60f, 60f);
        if (turntablePivot != null)
        {
            turntablePivot.localRotation = Quaternion.Euler(currentPitch, currentYaw, 0);
        }
    }

    public void OnZoom(float scrollDelta)
    {
        cameraDistance = Mathf.Clamp(cameraDistance - scrollDelta * zoomSpeed, MinDistance, MaxDistance);
        UpdateCameraTransform();
    }

    public void Cleanup()
    {
        if (currentMeshObj != null)
        {
            Destroy(currentMeshObj);
            currentMeshObj = null;
        }

        if (previewTexture != null)
        {
            if (previewCamera != null) previewCamera.targetTexture = null;
            previewTexture.Release();
            Destroy(previewTexture);
            previewTexture = null;
        }

        if (previewRoot != null)
        {
            Destroy(previewRoot);
            previewRoot = null;
        }

        isInitialized = false;
    }

    private void OnDestroy()
    {
        Cleanup();
    }
}
