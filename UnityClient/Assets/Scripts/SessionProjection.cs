using System.Collections.Generic;
using UnityEngine;

public abstract class SessionProjection : MonoBehaviour
{
    protected readonly Dictionary<string, GameObject> RenderedEntities =
        new Dictionary<string, GameObject>();
    private readonly List<GameObject> renderedTiles = new List<GameObject>();
    private readonly List<GameObject> renderedSceneComponents = new List<GameObject>();
    private string renderedSession = "";
    private string renderedLocation = "";

    public abstract string ProjectionMode { get; }

    public void Render(SessionEnvelopeDto envelope)
    {
        if (envelope == null || envelope.snapshot == null)
        {
            return;
        }
        ApplyTheme(envelope.theme);
        if (renderedSession != envelope.snapshot.session_id ||
            renderedLocation != envelope.snapshot.location_id)
        {
            foreach (GameObject tile in renderedTiles) Destroy(tile);
            renderedTiles.Clear();
            foreach (GameObject component in renderedSceneComponents) Destroy(component);
            renderedSceneComponents.Clear();
            foreach (GameObject entity in RenderedEntities.Values) Destroy(entity);
            RenderedEntities.Clear();
            renderedSession = envelope.snapshot.session_id;
            renderedLocation = envelope.snapshot.location_id;
            foreach (TileDto tile in envelope.snapshot.tilemap?.tiles ?? new TileDto[0])
            {
                if (tile == null) continue;
                GameObject rendered = GameObject.CreatePrimitive(PrimitiveType.Cube);
                rendered.transform.SetParent(transform, false);
                rendered.name = ProjectionMode + ":tile:" + tile.x + "," + tile.y;
                bool wall = tile.blocks_vision;
                float height = ProjectionMode == "3d-immersive" && wall ? 1f : 0.08f;
                rendered.transform.position = new Vector3(tile.x, height / 2f - 0.1f, tile.y);
                rendered.transform.localScale = new Vector3(0.98f, height, 0.98f);
                rendered.GetComponent<Renderer>().material.color = tile.terrain == "water"
                    ? new Color(0.15f, 0.35f, 0.65f)
                    : wall ? new Color(0.32f, 0.3f, 0.28f)
                    : tile.walkable ? new Color(0.55f, 0.5f, 0.42f)
                    : new Color(0.16f, 0.16f, 0.16f);
                renderedTiles.Add(rendered);
            }

            foreach (SceneComponentDto component in
                envelope.snapshot.scene_components ?? new SceneComponentDto[0])
            {
                if (component == null || string.IsNullOrEmpty(component.component_id))
                {
                    continue;
                }

                GameObject rendered = CreateSceneComponent(component);
                if (rendered == null)
                {
                    continue;
                }

                rendered.transform.SetParent(transform, false);
                rendered.name = ProjectionMode + ":scene:" + component.component_id;
                Vector3 position = ToWorldPosition(component.position);
                position.y += 0.25f;
                rendered.transform.position = position;
                if (component.mesh != null)
                {
                    rendered.transform.localScale *= 0.25f;
                }
                renderedSceneComponents.Add(rendered);
            }
        }

        foreach (var entity in envelope.snapshot.entities ?? new EntityDto[0])
        {
            if (entity == null || string.IsNullOrEmpty(entity.id))
            {
                continue;
            }

            if (!RenderedEntities.TryGetValue(entity.id, out var rendered))
            {
                rendered = CreateEntity(entity);
                rendered.transform.SetParent(transform, false);
                RenderedEntities.Add(entity.id, rendered);
                ApplyEntityPresentation(rendered, entity, envelope.theme);
            }

            rendered.transform.position = ToWorldPosition(entity.position);
        }

        RenderEvents(envelope.events ?? new SessionEventDto[0]);
    }

    protected virtual GameObject CreateEntity(EntityDto entity)
    {
        var rendered = GameObject.CreatePrimitive(PrimitiveType.Cube);
        rendered.name = ProjectionMode + ":" + entity.id;
        return rendered;
    }

    private GameObject CreateSceneComponent(SceneComponentDto component)
    {
        if (!string.IsNullOrEmpty(component.resource))
        {
            GameObject prefab = Resources.Load<GameObject>(component.resource);
            if (prefab == null)
            {
                Debug.LogError("Scene prefab could not be loaded from Resources: " + component.resource);
                return null;
            }
            return Instantiate(prefab);
        }

        ProceduralMeshDto data = component.mesh;
        if (data == null || data.vertices == null || data.vertices.Length < 3 ||
            data.vertices.Length > 256 || data.triangles == null ||
            data.triangles.Length < 3 || data.triangles.Length > 1536 ||
            data.triangles.Length % 3 != 0 ||
            !ColorUtility.TryParseHtmlString(data.color, out var color))
        {
            Debug.LogError("Accepted scene component has invalid visual asset data: " + component.component_id);
            return null;
        }

        foreach (Vector3 vertex in data.vertices)
        {
            if (float.IsNaN(vertex.x) || float.IsNaN(vertex.y) || float.IsNaN(vertex.z) ||
                float.IsInfinity(vertex.x) || float.IsInfinity(vertex.y) || float.IsInfinity(vertex.z) ||
                Mathf.Abs(vertex.x) > 2f || Mathf.Abs(vertex.y) > 2f || Mathf.Abs(vertex.z) > 2f)
            {
                Debug.LogError("Accepted scene component has out-of-bounds mesh data: " + component.component_id);
                return null;
            }
        }
        foreach (int index in data.triangles)
        {
            if (index < 0 || index >= data.vertices.Length)
            {
                Debug.LogError("Accepted scene component has an invalid triangle index: " + component.component_id);
                return null;
            }
        }

        bool hasMaterials = data.materials != null && data.materials.Length > 0;
        var colors = new List<Color>();
        if (hasMaterials)
        {
            if (data.materials.Length > 8 || data.triangle_materials == null ||
                data.triangle_materials.Length != data.triangles.Length / 3)
            {
                Debug.LogError("Accepted scene component has invalid material data: " + component.component_id);
                return null;
            }
            foreach (string material in data.materials)
            {
                if (!ColorUtility.TryParseHtmlString(material, out var parsed))
                {
                    Debug.LogError("Accepted scene component has an invalid material: " + component.component_id);
                    return null;
                }
                colors.Add(parsed);
            }
            foreach (int assignment in data.triangle_materials)
            {
                if (assignment < 0 || assignment >= colors.Count)
                {
                    Debug.LogError("Accepted scene component has an invalid material index: " + component.component_id);
                    return null;
                }
            }
        }
        else
        {
            colors.Add(color);
        }

        Shader shader = Shader.Find("Standard");
        if (shader == null)
        {
            Debug.LogError("The Standard shader is unavailable for procedural scene components");
            return null;
        }

        Mesh mesh = new Mesh { vertices = data.vertices };
        mesh.subMeshCount = colors.Count;
        var submeshes = new List<int>[colors.Count];
        for (int i = 0; i < submeshes.Length; i++)
        {
            submeshes[i] = new List<int>();
        }
        for (int i = 0; i < data.triangles.Length; i += 3)
        {
            int material = hasMaterials ? data.triangle_materials[i / 3] : 0;
            submeshes[material].Add(data.triangles[i]);
            submeshes[material].Add(data.triangles[i + 1]);
            submeshes[material].Add(data.triangles[i + 2]);
        }
        for (int i = 0; i < submeshes.Length; i++)
        {
            mesh.SetTriangles(submeshes[i], i);
        }
        mesh.RecalculateNormals();
        GameObject rendered = new GameObject(component.name);
        rendered.AddComponent<MeshFilter>().sharedMesh = mesh;
        var materials = new Material[colors.Count];
        for (int i = 0; i < materials.Length; i++)
        {
            materials[i] = new Material(shader) { color = colors[i] };
        }
        rendered.AddComponent<MeshRenderer>().materials = materials;
        return rendered;
    }

    protected abstract Vector3 ToWorldPosition(PositionDto position);

    private static void ApplyTheme(ThemeDto theme)
    {
        if (theme == null || theme.tokens == null || Camera.main == null)
        {
            return;
        }
        if (ColorUtility.TryParseHtmlString(theme.tokens.background, out var background))
        {
            Camera.main.backgroundColor = background;
        }
    }

    private static void ApplyEntityPresentation(
        GameObject rendered,
        EntityDto entity,
        ThemeDto theme)
    {
        if (entity.presentation != null && entity.presentation.scale > 0f)
        {
            rendered.transform.localScale *= entity.presentation.scale;
        }
        var renderer = rendered.GetComponent<Renderer>();
        var colorToken = entity.kind == "character"
            ? theme?.tokens?.accent
            : theme?.tokens?.primary;
        if (renderer != null &&
            !string.IsNullOrEmpty(colorToken) &&
            ColorUtility.TryParseHtmlString(colorToken, out var color))
        {
            renderer.material.color = color;
        }
    }

    protected virtual void RenderEvents(SessionEventDto[] events)
    {
    }
}
