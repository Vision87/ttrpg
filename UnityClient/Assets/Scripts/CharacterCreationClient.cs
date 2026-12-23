using System;
using System.Collections;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;

public sealed class CharacterCreationClient : MonoBehaviour
{
    private enum ClientScreen
    {
        Loading,
        Rulesets,
        Templates,
        Journeys,
        MapReview,
        JourneyText,
        Party,
        Drafts,
        Editing,
        Review,
        Board
    }

    private enum PortraitGenerationState
    {
        Closed,
        Composer,
        Progress,
        CandidatePreview
    }

    private ClientScreen screen = ClientScreen.Loading;
    private string apiBaseUrl;
    private string errorMessage = "";
    private string characterName = "";
    private string featSearchText = "";
    private string inspectedFeatId = "";
    private string draftId = "";
    private string characterId = "";
    private string adventureText = "";
    private string adventurePdfPickerStatus = "";
    private bool requestInProgress;
    private bool showAdventureIngestion;
    private bool analyzingJourneyMaps;
    private string journeyText = "";
    private string journeyTextTitle = "";
    private bool journeyTextComplete;
    private int journeyTextOffset;
    private readonly List<int> journeyTextPreviousOffsets = new List<int>();
    private ClientScreen journeyTextReturnScreen;
    private bool savingAppearanceForPortrait;
    private bool generatingPortrait;
    private bool showOnlyEligibleFeats;
    private RulesetOptionDto[] rulesets = new RulesetOptionDto[0];
    private DraftRecordDto[] savedDrafts = new DraftRecordDto[0];
    private AdventureOptionDto[] adventures = new AdventureOptionDto[0];
    private AdventureOptionDto selectedAdventure;
    private int selectedPartySize;
    private AdventureOptionDto reviewAdventure;
    private NarrativeFallbackDto reviewFallback;
    private int reviewLocationIndex;
    private int reviewDestinationIndex;
    private Texture2D reviewMapImage;
    private string reviewMapImageId = "";
    private string[] reviewGridFields = new string[6];
    private string reviewPaintKind = "floor";
    private string reviewLinkSourceX = "0";
    private string reviewLinkSourceY = "0";
    private string reviewLinkEntryX = "0";
    private string reviewLinkEntryY = "0";
    private bool showBlueprintDetails;
    private bool reviewingTextEvidence;
    private readonly Dictionary<string, string> evidenceQuotes = new Dictionary<string, string>();
    private string selectedBlueprintLocationId = "";
    private SceneAssetReadinessDto sceneAssetReadiness;
    private bool pollingSceneAssetJob;
    private bool pollingSceneDraftJob;
    private bool pollingRegenerationJob;
    private string regenerationJobId = "";
    private string regenerationStatus = "";
    private string regenerationError = "";
    private AdventurePartyDto assembledParty;
    private SessionEnvelopeDto journeyEnvelope;
    private bool immersiveJourneyView;
    private bool savedJourneyCamera;
    private Vector3 previousCameraPosition;
    private Quaternion previousCameraRotation;
    private bool previousCameraOrthographic;
    private float previousCameraSize;
    private string pendingDeleteId = "";
    private string pendingDeleteName = "";
    private bool pendingDeleteIsJourney;
    private RulesetOptionDto selectedRuleset;
    private RulesetFlowDto flow;
    private DraftResponseDto draft;
    private ThemeDto activeTheme;
    private Texture2D themeLogo;

#if UNITY_WEBGL && !UNITY_EDITOR
    [DllImport("__Internal")]
    private static extern void OpenAdventurePdfPicker(
        string gameObjectName,
        string callbackMethod);
#endif

    private const int MaxAdventurePdfBytes = 8 * 1024 * 1024;
    private const float MapAnalysisPollIntervalSeconds = 60f;
    private const int AdventureIngestionWindowId = 21473;
    private const int DeletionWindowId = 21474;
    private Texture2D themeBackground;
    private Texture2D themePanel;
    private Texture2D themeControl;
    private Texture2D themeControlHover;
    private Texture2D themeControlActive;
    private Texture2D themeMetalTrim;
    private Texture2D themeBoardFrame;
    private Font themeFont;
    private GUISkin defaultSkin;
    private GUISkin themedSkin;
    private GUIStyle boardFrameStyle;
    private string loadedThemeKey = "";
    private readonly Dictionary<string, string> textValues =
        new Dictionary<string, string>();
    private readonly Dictionary<string, DraftFieldValueDto> serverFieldValues =
        new Dictionary<string, DraftFieldValueDto>();
    private readonly Dictionary<string, HashSet<string>> selectedValues =
        new Dictionary<string, HashSet<string>>();
    private readonly Dictionary<string, float> skillRankValues =
        new Dictionary<string, float>();
    private readonly Dictionary<string, string> appearanceColors =
        new Dictionary<string, string>();
    private static readonly string[] SkinColorOptions =
    {
        "#FADCC3", "#F0C8AA", "#E1AF8C", "#C89673", "#AF7D5A", "#69412D"
    };
    private static readonly string[] HairColorOptions =
    {
        "#F0DC8C", "#DCA05A", "#B45A28", "#502D19", "#AFAFB5", "#503070"
    };
    private static readonly string[] ClothesColorOptions =
    {
        "#4472C4", "#9C2F2F", "#416B3D", "#70469D", "#D5D5D5", "#ECE1C5"
    };
    private static readonly string[] ClothesAccentColorOptions =
    {
        "#8C5A2B", "#A23E48", "#D3A14B", "#2F5D50", "#E3D7C2", "#343944"
    };
    private static readonly string[] PantsColorOptions =
    {
        "#4472C4", "#9C2F2F", "#416B3D", "#70469D", "#D5D5D5", "#8C5A2B"
    };
    private static readonly string[] IrisColorOptions =
    {
        "#604E41", "#436B4D", "#426A9D", "#735B37", "#67688E", "#3C3030"
    };
    private readonly HashSet<string> expandedChoiceFields = new HashSet<string>();
    private TacticalProjection tacticalProjection;
    private ImmersiveProjection immersiveProjection;
    private CharacterTurntablePreview turntablePreview;
    private AssetTurntablePreview assetTurntablePreview;
    private bool assetPreviewModalOpen = false;
    private int currentAssetProposalIndex = 0;
    private bool showExpanded3DPreview = false;
    private Vector2 scrollPosition;
    private Vector2 bodyScrollPosition;
    private string bodyScrollStepId = "";
    private Vector2 appearanceColorScrollPosition;
    private float editingAreaWidth;
    private float editingAreaHeight;
    private float editingChromeBottom;
    private Vector2 featListScrollPosition;
    private string selectedShopItemId = "";
    private string hoveredShopItemId = "";
    private string shopSearchText = "";
    private int shopCatalogPage;
    private Vector2 shopListScrollPosition;
    private Vector2 backpackScrollPosition;
    private Texture2D fallbackItemTexture;
    private const int ShopCatalogPageSize = 50;
    private bool portraitPickerOpen;
    private PortraitGenerationState portraitGenerationState;
    private string portraitFieldId = "";
    private string portraitSelectionReference = "";
    private string portraitSearchText = "";
    private string portraitGenerationDescription = "";
    private Vector2 portraitGalleryScrollPosition;
    private Vector2 portraitGenerationScrollPosition;
    private bool portraitDetailsExpanded;
    private Texture2D fallbackPortraitTexture;
    private Texture2D appliedGeneratedPortraitTexture;
    private Texture2D candidatePortraitTexture;
    private string appliedGeneratedPortraitReference = "";
    private string candidatePortraitId = "";
    private int candidateSwipeFingerId = -1;
    private Vector2 candidateSwipeStartPosition;
    private readonly HashSet<string> loadingGeneratedPortraitUrls =
        new HashSet<string>();
    private readonly HashSet<string> failedGeneratedPortraitUrls =
        new HashSet<string>();
    private readonly HashSet<string> reportedMissingPortraitReferences =
        new HashSet<string>();
    [SerializeField]
    private StepSummaryData stepSummaryData;
    private StepSummaryHeader stepSummaryHeader;

    private enum FeatRequirementState
    {
        Met,
        Unmet,
        CannotVerify
    }

    private sealed class FeatRequirementStatus
    {
        public string Description;
        public FeatRequirementState State;
    }

    private sealed class PortraitGalleryEntry
    {
        public PortraitPackDto Pack;
        public PortraitOptionDto Portrait;
        public GeneratedPortraitDto Generated;
    }

    private enum GeneratedPortraitImageTarget
    {
        Candidate,
        Applied,
        Library
    }

    private readonly Dictionary<string, Texture2D> generatedPortraitTextures =
        new Dictionary<string, Texture2D>();

    public void Configure(
        TacticalProjection tactical,
        ImmersiveProjection immersive)
    {
        tacticalProjection = tactical;
        immersiveProjection = immersive;
    }

    private void Start()
    {
        apiBaseUrl = ResolveApiBaseUrl();
        stepSummaryHeader = gameObject.AddComponent<StepSummaryHeader>();
        if (stepSummaryData != null && stepSummaryData.stepTitles != null)
        {
            stepSummaryHeader.UpdateSteps(
                new List<string>(stepSummaryData.stepTitles));
        }
        StartCoroutine(LoadRulesets());
    }

    private void OnDestroy()
    {
        CloseAssetPreviewModal();
        if (turntablePreview != null)
        {
            Destroy(turntablePreview.gameObject);
            turntablePreview = null;
        }
        foreach (var texture in generatedPortraitTextures.Values)
        {
            if (texture != null)
            {
                Destroy(texture);
            }
        }
        generatedPortraitTextures.Clear();
    }

    private void DrawAdventureIngestionModal()
    {
        float width = Mathf.Min(680f, Screen.width - 32f);
        float height = Mathf.Min(520f, Screen.height - 32f);
        Color previousColor = GUI.color;
        GUI.color = new Color(0f, 0f, 0f, 0.65f);
        GUI.DrawTexture(
            new Rect(0f, 0f, Screen.width, Screen.height),
            Texture2D.whiteTexture);
        GUI.color = previousColor;
        var window = new Rect(
            (Screen.width - width) / 2f,
            (Screen.height - height) / 2f,
            width,
            height);
        GUI.Window(
            AdventureIngestionWindowId,
            window,
            DrawAdventureIngestionWindow,
            "Add a journey");
    }

    private void DrawAdventureIngestionWindow(int windowId)
    {
        GUILayout.Label(
            "Paste adventure text or choose a PDF up to 8 MiB.",
            CreationUiStyles.Body);
        adventureText = GUILayout.TextArea(
            adventureText,
            GUILayout.MinHeight(220f),
            GUILayout.ExpandHeight(true));
        if (!string.IsNullOrEmpty(adventurePdfPickerStatus))
        {
            GUILayout.Label(adventurePdfPickerStatus, CreationUiStyles.Status);
        }
        if (analyzingJourneyMaps)
        {
            GUILayout.Label("Importing PDF and analyzing maps locally; this may take several minutes.", CreationUiStyles.Status);
        }
        if (!string.IsNullOrEmpty(errorMessage))
        {
            GUILayout.Label(errorMessage, ErrorStyle());
        }
        GUILayout.BeginHorizontal();
        bool wasEnabled = GUI.enabled;
        GUI.enabled = wasEnabled && !requestInProgress && !analyzingJourneyMaps;
        if (GUILayout.Button("Import text"))
        {
            StartCoroutine(IngestAdventureText());
        }
        if (GUILayout.Button("Choose PDF"))
        {
            OpenAdventurePdfFilePicker();
        }
        if (GUILayout.Button("Close"))
        {
            showAdventureIngestion = false;
        }
        GUI.enabled = wasEnabled;
        GUILayout.EndHorizontal();
        GUI.DragWindow(new Rect(0f, 0f, 10000f, 24f));
    }

    private IEnumerator IngestAdventureText()
    {
        if (string.IsNullOrWhiteSpace(adventureText))
        {
            SetError("Enter adventure text before importing.");
            yield break;
        }
        var request = new IngestAdventureTextRequestDto { text = adventureText };
        yield return IngestAdventure(JsonUtility.ToJson(request));
    }

    private void OpenAdventurePdfFilePicker()
    {
        if (selectedRuleset == null)
        {
            SetError("Choose a game before importing an adventure.");
            return;
        }
        errorMessage = "";
        adventurePdfPickerStatus = "Opening PDF picker...";
#if UNITY_WEBGL && !UNITY_EDITOR
        OpenAdventurePdfPicker(gameObject.name, "OnAdventurePdfSelected");
#else
        adventurePdfPickerStatus = "";
        SetError("PDF upload is available in the WebGL build.");
#endif
    }

    public void OnAdventurePdfSelected(string result)
    {
        if (string.IsNullOrEmpty(result) ||
            result.StartsWith("cancelled:", StringComparison.Ordinal))
        {
            adventurePdfPickerStatus = "";
            return;
        }
        adventurePdfPickerStatus = "";
        if (result.StartsWith("error:", StringComparison.Ordinal))
        {
            SetError(result.Substring("error:".Length));
            return;
        }
        if (!showAdventureIngestion)
        {
            return;
        }
        int maxEncodedLength = 4 * ((MaxAdventurePdfBytes + 2) / 3);
        if (result.Length > maxEncodedLength)
        {
            SetError("Adventure PDFs must be 8 MiB or smaller.");
            return;
        }
        StartCoroutine(
            IngestAdventurePdf(
                JsonUtility.ToJson(
                    new IngestAdventurePdfRequestDto { pdf_base64 = result })));
    }

    public void OnJourneyRetryPdfSelected(string result)
    {
        adventurePdfPickerStatus = "";
        if (string.IsNullOrEmpty(result) || result.StartsWith("cancelled:", StringComparison.Ordinal))
        {
            return;
        }
        if (result.StartsWith("error:", StringComparison.Ordinal))
        {
            SetError(result.Substring("error:".Length));
            return;
        }
        if (screen != ClientScreen.MapReview || reviewAdventure == null)
        {
            return;
        }
        int maxEncodedLength = 4 * ((MaxAdventurePdfBytes + 2) / 3);
        if (result.Length > maxEncodedLength)
        {
            SetError("Adventure PDFs must be 8 MiB or smaller.");
            return;
        }
        StartCoroutine(RetryJourneyMapAnalysis(
            JsonUtility.ToJson(new IngestAdventurePdfRequestDto { pdf_base64 = result })));
    }

    private IEnumerator IngestAdventure(string requestBody)
    {
        if (selectedRuleset == null)
        {
            SetError("Choose a game before importing an adventure.");
            yield break;
        }
        string rulesetId = selectedRuleset.id;
        bool imported = false;
        yield return SendRequest(
            "POST",
            "/api/rulesets/" + Uri.EscapeDataString(rulesetId) + "/adventures/ingest",
            requestBody,
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }
                var result = JsonUtility.FromJson<AdventureIngestResponseDto>(response);
                if (result == null || result.adventure == null)
                {
                    SetError("The service returned an invalid adventure.");
                    return;
                }
                ApplyImportedAdventure(result.adventure);
                imported = true;
            });
        if (!imported && string.IsNullOrEmpty(errorMessage))
        {
            SetError("The adventure could not be imported.");
        }
    }

    private void ApplyImportedAdventure(AdventureOptionDto adventure)
    {
        AddAdventure(adventure);
        selectedAdventure = adventure;
        selectedPartySize = adventure.party_size;
        assembledParty = null;
        showAdventureIngestion = false;
        adventureText = "";
        screen = ClientScreen.Templates;
    }

    private IEnumerator IngestAdventurePdf(string requestBody)
    {
        if (selectedRuleset == null)
        {
            SetError("Choose a game before importing an adventure.");
            yield break;
        }
        string path = "/api/rulesets/" + Uri.EscapeDataString(selectedRuleset.id) +
            "/adventures/ingest/jobs";
        analyzingJourneyMaps = true;
        string jobId = null;
        yield return SendRequest("POST", path, requestBody, (status, response) => {
            if (!IsSuccess(status))
            {
                SetError(string.IsNullOrEmpty(response) ? "Unable to start PDF import; check the local service connection." : response);
                return;
            }
            MapAnalysisJobDto job = JsonUtility.FromJson<MapAnalysisJobDto>(response);
            if (job == null || string.IsNullOrEmpty(job.job_id))
            {
                SetError("The service returned an invalid PDF import job.");
                return;
            }
            jobId = job.job_id;
        });
        while (!string.IsNullOrEmpty(jobId))
        {
            yield return new WaitForSecondsRealtime(MapAnalysisPollIntervalSeconds);
            MapAnalysisJobDto result = null;
            bool requestFailed = false;
            yield return SendRequest("GET", path + "/" + Uri.EscapeDataString(jobId), null, (status, response) => {
                if (!IsSuccess(status))
                {
                    SetError(string.IsNullOrEmpty(response) ? "Unable to check PDF import; check the local service connection." : response);
                    requestFailed = true;
                    return;
                }
                result = JsonUtility.FromJson<MapAnalysisJobDto>(response);
            });
            if (requestFailed)
            {
                break;
            }
            if (result == null || string.IsNullOrEmpty(result.status))
            {
                SetError("The service returned an invalid PDF import status.");
                break;
            }
            if (result.status == "running")
            {
                continue;
            }
            if (result.status == "failed")
            {
                SetError(string.IsNullOrEmpty(result.message) ? "PDF import failed." : result.message);
                break;
            }
            if (result.status != "complete" || result.adventure == null)
            {
                SetError("The service returned an invalid PDF import result.");
                break;
            }
            ApplyImportedAdventure(result.adventure);
            break;
        }
        analyzingJourneyMaps = false;
    }

    private void AddAdventure(AdventureOptionDto adventure)
    {
        var updated = new List<AdventureOptionDto>();
        foreach (var existing in adventures)
        {
            if (existing != null && existing.id != adventure.id)
            {
                updated.Add(existing);
            }
        }
        updated.Add(adventure);
        adventures = updated.ToArray();
    }

    private IEnumerator AssembleAdventureParty()
    {
        assembledParty = null;
        if (selectedAdventure == null || selectedRuleset == null ||
            string.IsNullOrEmpty(characterId))
        {
            SetError("Choose a journey and save a primary character first.");
            yield break;
        }
        string request = selectedAdventure.party_size_max > selectedAdventure.party_size
            ? JsonUtility.ToJson(new AdventurePartySizeRequestDto {
                character_id = characterId, party_size = selectedPartySize
            })
            : JsonUtility.ToJson(new AdventurePartyRequestDto { character_id = characterId });
        string path = "/api/rulesets/" +
            Uri.EscapeDataString(selectedRuleset.id) +
            "/adventures/" +
            Uri.EscapeDataString(selectedAdventure.id) +
            "/party";
        yield return SendRequest(
            "POST",
            path,
            request,
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }
                var result = JsonUtility.FromJson<AdventurePartyResponseDto>(response);
                if (result == null || result.party == null)
                {
                    SetError("The service returned an invalid party roster.");
                    return;
                }
                assembledParty = result.party;
            });
    }

    private void DrawAdventureParty()
    {
        GUILayout.Label("Journey party", CreationUiStyles.Title);
        GUILayout.Label(
            selectedAdventure != null ? selectedAdventure.title : "Selected journey",
            CreationUiStyles.Section);
        if (assembledParty == null)
        {
            GUILayout.Label("The party roster is unavailable.", CreationUiStyles.Body);
            return;
        }
        GUILayout.Label(
            characterName + " - Primary character (player-controlled)",
            CreationUiStyles.Section);
        GUILayout.Label(
            "Level " + assembledParty.primary_level,
            CreationUiStyles.Caption);
        foreach (var npc in assembledParty.npcs ?? new CampaignNpcDto[0])
        {
            if (npc == null)
            {
                continue;
            }
            GUILayout.BeginVertical(GUI.skin.box);
            GUILayout.Label(npc.name, CreationUiStyles.Section);
            GUILayout.Label(npc.role, CreationUiStyles.Caption);
            GUILayout.Label(
                npc.player_controlled
                    ? "Unexpected player-controlled NPC"
                    : "System-controlled NPC",
                CreationUiStyles.Body);
            if (!string.IsNullOrEmpty(npc.description))
            {
                GUILayout.Label(npc.description, CreationUiStyles.Body);
            }
            GUILayout.EndVertical();
        }
        GUILayout.Label(
            "Party size: " + assembledParty.party_size,
            CreationUiStyles.Caption);
        if (CreationUiStyles.PrimaryButton("Start local board session"))
        {
            StartCoroutine(StartJourneySession());
        }
    }

    private static string ResolveApiBaseUrl()
    {
        if (string.IsNullOrEmpty(Application.absoluteURL))
        {
            return "http://127.0.0.1:8000";
        }

        return new Uri(Application.absoluteURL).GetLeftPart(UriPartial.Authority);
    }

    private IEnumerator LoadRulesets()
    {
        yield return SendRequest(
            "GET",
            "/api/rulesets",
            null,
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }

                var result = JsonUtility.FromJson<RulesetListDto>(response);
                rulesets = result?.rulesets ?? new RulesetOptionDto[0];
                screen = ClientScreen.Rulesets;
            });
    }

    private void OnGUI()
    {
        LoadThemeAssets();
        ApplyThemeStyles();
        CreationIcons.EnsureLoaded();
        if (screen != ClientScreen.Board)
        {
            CreationUiStyles.Configure(
                themeFont,
                defaultSkin != null ? defaultSkin.font : null,
                ThemeColor("accent", new Color(0.82f, 0.62f, 0.30f)),
                ThemeColor("text", new Color(0.94f, 0.89f, 0.78f)),
                ThemeColor("background", new Color(0.08f, 0.065f, 0.055f)),
                ThemeColor("surface", new Color(0.15f, 0.12f, 0.095f)),
                themeControl,
                themeControlHover,
                themeControlActive);
            CreationUiStyles.Ensure();
        }
        if (portraitGenerationState != PortraitGenerationState.Closed)
        {
            DrawPortraitGenerationOverlay();
            RestoreThemeColors();
            return;
        }
        if (portraitPickerOpen)
        {
            DrawPortraitPickerOverlay();
            RestoreThemeColors();
            return;
        }
        if (assetPreviewModalOpen)
        {
            DrawAssetProposalPreviewOverlay();
            RestoreThemeColors();
            return;
        }
        bool previousEnabled = GUI.enabled;
        if (!string.IsNullOrEmpty(pendingDeleteId))
        {
            GUI.enabled = false;
        }
        if (screen != ClientScreen.Board)
        {
            DrawCreationSurfaces();
        }
        else
        {
            DrawBoardFrame();
            GUILayout.BeginArea(new Rect(12, 12, 340, Screen.height - 24));
        }

        if (screen == ClientScreen.Editing && !requestInProgress)
        {
            DrawEditingShell();
        }
        else
        {
            scrollPosition = GUILayout.BeginScrollView(scrollPosition);
            DrawBrandHeader(forceShowLogo: true);
            if (!string.IsNullOrEmpty(errorMessage))
            {
                GUILayout.Label(errorMessage, ErrorStyle());
            }

            if (requestInProgress || analyzingJourneyMaps)
            {
                GUILayout.Label(
                    analyzingJourneyMaps
                        ? "Analyzing journey maps locally; this may take several minutes..."
                        : savingAppearanceForPortrait
                        ? "Saving appearance details before portrait generation..."
                        : generatingPortrait
                            ? "Generating portrait with ComfyUI..."
                            : "Connecting to local game service...",
                    CreationUiStyles.Status);
            }
            else
            {
                switch (screen)
                {
                    case ClientScreen.Loading:
                        GUILayout.Label("Loading installed rulesets...", CreationUiStyles.Status);
                        break;
                    case ClientScreen.Rulesets:
                        DrawRulesets();
                        break;
                    case ClientScreen.Templates:
                        DrawTemplateSelection();
                        break;
                    case ClientScreen.Journeys:
                        DrawJourneys();
                        break;
                    case ClientScreen.MapReview:
                        DrawMapReview();
                        break;
                    case ClientScreen.JourneyText:
                        DrawJourneyText();
                        break;
                    case ClientScreen.Party:
                        DrawAdventureParty();
                        break;
                    case ClientScreen.Drafts:
                        DrawDraftList();
                        break;
                    case ClientScreen.Review:
                        DrawReview();
                        break;
                    case ClientScreen.Board:
                        DrawBoardStatus();
                        break;
                }
            }
            GUILayout.EndScrollView();
        }
        GUILayout.EndArea();
        GUI.enabled = previousEnabled;
        if (screen == ClientScreen.Journeys && showAdventureIngestion)
        {
            DrawAdventureIngestionModal();
        }
        if (!string.IsNullOrEmpty(pendingDeleteId))
        {
            DrawDeletionModal();
        }
        RestoreThemeColors();
    }

    private void DrawBrandHeader(bool forceShowLogo)
    {
        UiLayout.Density density = UiLayout.CurrentDensity;
        bool showLogo = forceShowLogo || density.ShowLogo;
        if (showLogo && themeLogo != null)
        {
            float size = forceShowLogo && density.LogoSize <= 0f ? 64f : Mathf.Max(40f, density.LogoSize);
            if (forceShowLogo && screen == ClientScreen.Rulesets)
            {
                size = Mathf.Max(size, 64f);
            }
            GUILayout.Label(themeLogo, GUILayout.Width(size), GUILayout.Height(size));
        }
        GUILayout.Label("Universal RPG Board", CreationUiStyles.Title);
    }

    private void DrawEditingShell()
    {
        DrawBrandHeader(forceShowLogo: false);
        if (!string.IsNullOrEmpty(errorMessage))
        {
            GUILayout.Label(errorMessage, ErrorStyle());
        }

        UiLayout.Density density = UiLayout.CurrentDensity;
        if (showExpanded3DPreview)
        {
            if (CreationUiStyles.TertiaryButton(
                "Back to Editor",
                GUILayout.ExpandWidth(true)))
            {
                showExpanded3DPreview = false;
            }
            float previewWidth = editingAreaWidth;
            float previewHeight = Mathf.Max(
                160f,
                editingAreaHeight - density.TertiaryHeight - 24f);
            DrawTurntablePreview(
                previewWidth,
                previewHeight,
                horizontalLayout: Screen.width >= UiLayout.SmMax);
        }
        else
        {
            DrawCompactTurntablePreview(editingAreaWidth);
            DrawCreationStep();
        }
    }

    private void EnsureTurntablePreview()
    {
        if (turntablePreview == null)
        {
            var previewObj = new GameObject("CharacterTurntablePreview");
            turntablePreview = previewObj.AddComponent<CharacterTurntablePreview>();
            turntablePreview.Initialize();
            var recipe = draft?.model_recipe ?? draft?.draft?.model_recipe;
            if (recipe != null)
            {
                turntablePreview.UpdateRecipe(recipe);
            }
        }
    }

    private void DrawTurntablePreview(
        float width,
        float height,
        bool horizontalLayout = false)
    {
        EnsureTurntablePreview();
        if (turntablePreview == null || turntablePreview.PreviewTexture == null)
        {
            GUILayout.BeginVertical(GUI.skin.box, GUILayout.Width(width), GUILayout.Height(height));
            GUILayout.Label(
                "The 3D preview is unavailable on this device.",
                CreationUiStyles.Caption);
            GUILayout.EndVertical();
            return;
        }

        if (horizontalLayout)
        {
            GUILayout.BeginHorizontal(
                GUI.skin.box,
                GUILayout.Width(width),
                GUILayout.Height(height));
            float previewColumnWidth = Mathf.Clamp(width * 0.4f, 220f, 330f);
            GUILayout.BeginVertical(
                GUILayout.Width(previewColumnWidth),
                GUILayout.ExpandHeight(true));
            GUILayout.Label("3D CHARACTER PREVIEW", CreationUiStyles.Caption);
            DrawPreviewTexture(
                previewColumnWidth - 16f,
                Mathf.Clamp(height * 0.58f, 80f, 300f));
            DrawPreviewRotationControls();
            GUILayout.EndVertical();

            GUILayout.Space(8f);
            GUILayout.BeginVertical(
                GUILayout.ExpandWidth(true),
                GUILayout.ExpandHeight(true));
            DrawAppearanceColors(
                width - previewColumnWidth - 32f,
                Mathf.Max(60f, height - 64f));
            GUILayout.EndVertical();
            GUILayout.EndHorizontal();
            return;
        }

        GUILayout.BeginVertical(GUI.skin.box, GUILayout.Width(width), GUILayout.Height(height));
        GUILayout.Label("3D CHARACTER PREVIEW", CreationUiStyles.Caption);
        float textureHeight = Mathf.Clamp(height * 0.34f, 80f, 240f);
        DrawPreviewTexture(width - 16f, textureHeight);
        DrawPreviewRotationControls();

        float appearanceHeight = Mathf.Max(60f, height - textureHeight - 116f);
        DrawAppearanceColors(width - 16f, appearanceHeight);
        GUILayout.EndVertical();
    }

    private void DrawCompactTurntablePreview(float width)
    {
        EnsureTurntablePreview();
        float height = Mathf.Clamp(editingAreaHeight * 0.22f, 112f, 160f);
        GUILayout.BeginHorizontal(
            GUI.skin.box,
            GUILayout.Width(width),
            GUILayout.Height(height));

        float previewWidth = Mathf.Clamp(width * 0.38f, 96f, 220f);
        GUILayout.BeginVertical(
            GUILayout.Width(previewWidth),
            GUILayout.ExpandHeight(true));
        GUILayout.Label("3D PREVIEW", CreationUiStyles.Caption);
        bool previewAvailable =
            turntablePreview != null && turntablePreview.PreviewTexture != null;
        if (previewAvailable)
        {
            DrawPreviewTexture(
                previewWidth - 16f,
                Mathf.Max(60f, height - 40f));
        }
        else
        {
            GUILayout.Label(
                "Preview unavailable on this device.",
                CreationUiStyles.Caption);
        }
        GUILayout.EndVertical();

        GUILayout.Space(8f);
        GUILayout.BeginVertical(
            GUILayout.ExpandWidth(true),
            GUILayout.ExpandHeight(true));
        if (previewAvailable)
        {
            GUILayout.Label(
                "Drag to rotate. Open for color controls.",
                CreationUiStyles.Caption);
            DrawPreviewRotationControls(compact: true);
            if (CreationUiStyles.TertiaryButton(
                "Customize Preview",
                GUILayout.ExpandWidth(true)))
            {
                showExpanded3DPreview = true;
            }
        }
        else
        {
            GUILayout.Label(
                "Continue editing your character below.",
                CreationUiStyles.Caption);
        }
        GUILayout.EndVertical();
        GUILayout.EndHorizontal();
    }
    private void DrawPreviewTexture(float width, float height)
    {
        Rect previewRect = GUILayoutUtility.GetRect(width, height);
        GUI.DrawTexture(previewRect, turntablePreview.PreviewTexture, ScaleMode.ScaleToFit);

        int controlId = GUIUtility.GetControlID(FocusType.Passive);
        Event evt = Event.current;
        if (evt.type == EventType.MouseDown && previewRect.Contains(evt.mousePosition))
        {
            GUIUtility.hotControl = controlId;
            evt.Use();
        }
        else if (evt.type == EventType.MouseDrag && GUIUtility.hotControl == controlId)
        {
            turntablePreview.OnDrag(evt.delta);
            evt.Use();
        }
        else if (evt.type == EventType.MouseUp && GUIUtility.hotControl == controlId)
        {
            GUIUtility.hotControl = 0;
            evt.Use();
        }
        else if (evt.type == EventType.ScrollWheel && previewRect.Contains(evt.mousePosition))
        {
            turntablePreview.OnZoom(evt.delta.y);
            evt.Use();
        }
    }

    private void DrawPreviewRotationControls(bool compact = false)
    {
        GUILayout.BeginHorizontal();
        if (CreationUiStyles.IconButton(new GUIContent("↺"), GUILayout.Width(36), GUILayout.Height(24)))
        {
            turntablePreview.OnDrag(new Vector2(-30f, 0));
        }
        if (CreationUiStyles.IconButton(new GUIContent("↻"), GUILayout.Width(36), GUILayout.Height(24)))
        {
            turntablePreview.OnDrag(new Vector2(30f, 0));
        }
        if (!compact)
        {
            GUILayout.FlexibleSpace();
            GUILayout.Label("Drag to spin", CreationUiStyles.Caption);
        }
        GUILayout.EndHorizontal();
    }

    private void DrawAppearanceColors(float width, float height)
    {
        ModelRecipeDto recipe = draft?.model_recipe ?? draft?.draft?.model_recipe;
        string raceProfile = recipe != null &&
            !string.IsNullOrEmpty(recipe.race_profile)
                ? recipe.race_profile
                : "human";
        string raceChoice = recipe?.race_choice_id;
        string raceLabel = !string.IsNullOrEmpty(raceChoice)
            ? raceChoice.Replace("race.", "").Replace(".", " ").ToUpperInvariant()
            : raceProfile.ToUpperInvariant();
        GUILayout.Space(4f);
        GUILayout.Label(
            "MODEL COLOR CUSTOMIZATION - " + raceLabel,
            CreationUiStyles.Caption);
        GUILayout.Label(
            "Each swatch changes only its listed area. Default resets that row.",
            CreationUiStyles.Caption,
            GUILayout.Width(width));
        appearanceColorScrollPosition = GUILayout.BeginScrollView(
            appearanceColorScrollPosition,
            GUILayout.Height(height));
        DrawAppearanceColorRow(
            "Skin tone",
            "Face, neck, ears, exposed arms and hands.",
            "skin",
            GetRaceColorOptions(recipe, "skin", SkinColorOptions),
            width);
        DrawAppearanceColorRow(
            "Hair color",
            "Scalp, beard and eyebrows.",
            "hair",
            GetRaceColorOptions(recipe, "hair", HairColorOptions),
            width);
        DrawAppearanceColorRow(
            "Upper clothing",
            "Torso garment and sleeves; metal armor stays unchanged.",
            "cloths",
            ClothesColorOptions,
            width);
        DrawAppearanceColorRow(
            "Clothing accents",
            "Belts, straps, cuffs, boots and garment trim.",
            "secondary",
            ClothesAccentColorOptions,
            width);
        DrawAppearanceColorRow(
            "Trouser fabric",
            "Leg fabric; armored leg pieces stay unchanged.",
            "pants",
            PantsColorOptions,
            width);
        DrawAppearanceColorRow(
            "Eye iris",
            "Colored rings only; eye whites and pupils stay fixed.",
            "iris",
            GetRaceColorOptions(recipe, "iris", IrisColorOptions),
            width);
        GUILayout.EndScrollView();
    }

    private static string[] GetRaceColorOptions(
        ModelRecipeDto recipe,
        string tintName,
        string[] fallback)
    {
        if (recipe == null || string.IsNullOrEmpty(recipe.race_choice_id))
        {
            return fallback;
        }

        string[] options = recipe?.GetAppearanceColorOptions(tintName);
        return options ?? Array.Empty<string>();
    }

    private void DrawAppearanceColorRow(
        string label,
        string description,
        string tintName,
        string[] options,
        float width)
    {
        GUILayout.BeginVertical();
        bool inlineLayout = width >= 360f;
        if (inlineLayout)
        {
            GUILayout.BeginHorizontal();
            float labelWidth = Mathf.Clamp(width * 0.3f, 96f, 132f);
            GUILayout.BeginVertical(GUILayout.Width(labelWidth));
            GUILayout.Label(label, CreationUiStyles.Caption);
            GUILayout.Label(
                description,
                CreationUiStyles.Caption,
                GUILayout.Width(labelWidth));
            GUILayout.EndVertical();
            GUILayout.Space(6f);
        }
        else
        {
            GUILayout.Label(label, CreationUiStyles.Caption);
            GUILayout.Label(description, CreationUiStyles.Caption, GUILayout.Width(width));
        }

        GUILayout.BeginHorizontal();
        appearanceColors.TryGetValue(tintName, out var selectedColor);
        foreach (string option in options)
        {
            if (!ColorUtility.TryParseHtmlString(option, out var color))
            {
                continue;
            }

            Color previousBackground = GUI.backgroundColor;
            GUI.backgroundColor = color;
            bool selected = string.Equals(selectedColor, option, StringComparison.OrdinalIgnoreCase);
            bool clicked = GUILayout.Button(
                new GUIContent(selected ? "✓" : "", option),
                GUILayout.Width(22f),
                GUILayout.Height(24f));
            GUI.backgroundColor = previousBackground;
            if (clicked)
            {
                SelectAppearanceColor(tintName, option);
            }
        }

        if (GUILayout.Button("Default", GUILayout.Width(48f), GUILayout.Height(24f)))
        {
            SelectAppearanceColor(tintName, "");
        }
        GUILayout.EndHorizontal();
        GUILayout.Space(4f);
        if (inlineLayout)
        {
            GUILayout.EndHorizontal();
        }
        GUILayout.EndVertical();
    }

    private void SelectAppearanceColor(string tintName, string color)
    {
        bool hadPrevious = appearanceColors.TryGetValue(tintName, out var previousColor);
        if (string.IsNullOrEmpty(color))
        {
            appearanceColors.Remove(tintName);
        }
        else
        {
            appearanceColors[tintName] = color;
        }
        StartCoroutine(SaveAppearanceColor(tintName, hadPrevious, previousColor));
    }

    private IEnumerator SaveAppearanceColor(
        string changedTint,
        bool hadPrevious,
        string previousColor)
    {
        if (string.IsNullOrEmpty(draftId))
        {
            errorMessage = "Save a character draft before customizing its colors.";
            RestoreAppearanceColor(changedTint, hadPrevious, previousColor);
            yield break;
        }

        var payload = new AppearanceColorUpdateRequestDto
        {
            tint_name = changedTint,
            color = appearanceColors.TryGetValue(changedTint, out var selectedColor)
                ? selectedColor
                : ""
        };
        yield return SendRequest(
            "PUT",
            "/api/drafts/" + Uri.EscapeDataString(draftId) + "/appearance/colors",
            JsonUtility.ToJson(payload),
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    RestoreAppearanceColor(changedTint, hadPrevious, previousColor);
                    SetError(response);
                    return;
                }

                var updated = JsonUtility.FromJson<DraftResponseDto>(response);
                if (updated == null || updated.draft == null)
                {
                    RestoreAppearanceColor(changedTint, hadPrevious, previousColor);
                    SetError("The service returned an invalid color update.");
                    return;
                }
                ApplyDraft(updated, preserveLocalValues: true);
            });
    }

    private void RestoreAppearanceColor(
        string tintName,
        bool hadPrevious,
        string previousColor)
    {
        if (hadPrevious)
        {
            appearanceColors[tintName] = previousColor;
        }
        else
        {
            appearanceColors.Remove(tintName);
        }
    }

    private void DrawRulesets()
    {
        GUILayout.Label("Choose a role-playing game", CreationUiStyles.Title);
        foreach (var ruleset in rulesets)
        {
            if (CreationUiStyles.PrimaryButton(ruleset.name + " (" + ruleset.id + ")"))
            {
                selectedRuleset = ruleset;
                selectedAdventure = null;
                assembledParty = null;
                activeTheme = ruleset.theme;
                errorMessage = "";
                StartCoroutine(LoadFlow(ruleset.id));
            }
            GUILayout.Space(UiLayout.CurrentDensity.Spacing);
        }
    }

    private IEnumerator LoadFlow(string rulesetId)
    {
        yield return SendRequest(
            "GET",
            "/api/rulesets/" + Uri.EscapeDataString(rulesetId) + "/flow",
            null,
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    screen = ClientScreen.Rulesets;
                    return;
                }

                flow = JsonUtility.FromJson<RulesetFlowDto>(response);
                expandedChoiceFields.Clear();
                activeTheme = flow.theme;
                screen = ClientScreen.Templates;
            });
    }

    private void DrawTemplateSelection()
    {
        GUILayout.Label("Create a " + selectedRuleset.name + " character", CreationUiStyles.Title);
        if (selectedAdventure != null)
        {
            GUILayout.Label(
                "Journey: " + selectedAdventure.title,
                CreationUiStyles.Section);
            if (selectedAdventure.recommended_level_min > 0)
            {
                GUILayout.Label("Recommended levels: " + selectedAdventure.recommended_level_min +
                    "-" + selectedAdventure.recommended_level_max + " (advisory)",
                    CreationUiStyles.Caption);
            }
            if (selectedAdventure.party_size_max > selectedAdventure.party_size)
            {
                GUILayout.Label("Party size: " + selectedPartySize + " (recommended " +
                    selectedAdventure.party_size + "-" + selectedAdventure.party_size_max + ")",
                    CreationUiStyles.Caption);
                GUILayout.BeginHorizontal();
                if (CreationUiStyles.SecondaryButton("Fewer party members"))
                {
                    selectedPartySize = Math.Max(selectedAdventure.party_size, selectedPartySize - 1);
                }
                if (CreationUiStyles.SecondaryButton("More party members"))
                {
                    selectedPartySize = Math.Min(selectedAdventure.party_size_max, selectedPartySize + 1);
                }
                GUILayout.EndHorizontal();
            }
        }
        if (CreationUiStyles.PrimaryButton(
            selectedAdventure == null ? "Choose the journey" : "Change the journey"))
        {
            StartCoroutine(LoadAdventures());
        }
        characterName = GUILayout.TextField(characterName, CreationUiStyles.Input);
        GUILayout.Space(8);
        GUILayout.Label("Choose a starting point", CreationUiStyles.Section);
        if (CreationUiStyles.PrimaryButton("Create new character"))
        {
            StartCoroutine(CreateDraft(""));
        }

        GUILayout.Space(8);
        if (CreationUiStyles.SecondaryButton(
            CreationIcons.ActionContent(CreationIcons.Save, "Resume a saved draft")))
        {
            StartCoroutine(LoadDraftList());
        }

        foreach (var template in flow.templates ?? new CharacterTemplateOptionDto[0])
        {
            GUILayout.Space(UiLayout.CurrentDensity.Spacing);
            if (CreationUiStyles.SecondaryButton("Use template: " + template.name))
            {
                StartCoroutine(CreateDraft(template.id));
            }
        }
        GUILayout.Space(8);
        if (CreationUiStyles.TertiaryButton("Back to rulesets"))
        {
            screen = ClientScreen.Rulesets;
        }
    }

    private IEnumerator LoadAdventures()
    {
        if (selectedRuleset == null)
        {
            SetError("Choose a game before browsing journeys.");
            yield break;
        }
        string selectedRulesetId = selectedRuleset.id;
        errorMessage = "";
        screen = ClientScreen.Journeys;

        yield return SendRequest(
            "GET",
            "/api/rulesets/" + Uri.EscapeDataString(selectedRulesetId) + "/adventures",
            null,
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    adventures = new AdventureOptionDto[0];
                    SetError(response);
                    return;
                }

                var result = JsonUtility.FromJson<AdventureListDto>(response);
                if (result == null || result.adventures == null)
                {
                    adventures = new AdventureOptionDto[0];
                    SetError("The service returned an invalid adventure list.");
                    return;
                }

                var matchingAdventures = new List<AdventureOptionDto>();
                foreach (var adventure in result.adventures)
                {
                    if (adventure != null &&
                        adventure.ruleset_id == selectedRulesetId)
                    {
                        matchingAdventures.Add(adventure);
                    }
                }
                adventures = matchingAdventures.ToArray();
            });
    }

    private void DrawJourneys()
    {
        GUILayout.Label("Choose the journey", CreationUiStyles.Title);
        GUILayout.Label(
            "Journeys for " + selectedRuleset.name,
            CreationUiStyles.Section);
        if (CreationUiStyles.SecondaryButton("Add journey from text or PDF"))
        {
            adventureText = "";
            showAdventureIngestion = true;
        }
        if (adventures.Length == 0)
        {
            GUILayout.Label(
                "No journeys are available for this game yet.",
                CreationUiStyles.Body);
        }

        foreach (var adventure in adventures)
        {
            GUILayout.BeginVertical(GUI.skin.box);
            GUILayout.BeginHorizontal();
            GUILayout.Label(
                string.IsNullOrEmpty(adventure.title)
                    ? "Untitled adventure"
                    : adventure.title,
                CreationUiStyles.Section,
                GUILayout.ExpandWidth(true));
            if (DeleteItemButton("Delete journey"))
            {
                pendingDeleteId = adventure.id;
                pendingDeleteName = string.IsNullOrEmpty(adventure.title) ? "this journey" : adventure.title;
                pendingDeleteIsJourney = true;
            }
            GUILayout.EndHorizontal();
            GUILayout.Label(
                adventure.recommended_level_min > 0
                    ? "Recommended levels: " + adventure.recommended_level_min + "-" +
                        adventure.recommended_level_max + " (advisory)"
                    : adventure.required_level > 0
                    ? "Required level: " + adventure.required_level
                    : "Required level: Not specified",
                CreationUiStyles.Caption);
            GUILayout.Label(
                adventure.party_size_max > adventure.party_size
                    ? "Party size: " + adventure.party_size + "-" + adventure.party_size_max
                    : adventure.party_size > 0
                    ? "Party size: " + adventure.party_size
                    : "Party size: Not specified",
                CreationUiStyles.Caption);
            GUILayout.Label(
                string.IsNullOrEmpty(adventure.presentation)
                    ? "No presentation available."
                    : adventure.presentation,
                CreationUiStyles.Body);
            if (CreationUiStyles.SecondaryButton("Read journey text"))
            {
                StartCoroutine(LoadJourneyText(adventure, ClientScreen.Journeys));
            }
            if (adventure.map_analysis != null)
            {
                foreach (string warning in adventure.map_analysis.warnings ?? new string[0])
                {
                    GUILayout.Label(warning, CreationUiStyles.Caption);
                }
            }
            foreach (AdventureLocationDto location in adventure.locations ?? new AdventureLocationDto[0])
            {
                if (location.status != "accepted")
                {
                    string reason = location.status == "rejected" ? "Map was rejected" :
                        !string.IsNullOrEmpty(location.issue) ? location.issue : "Map awaits review";
                    GUILayout.Label(location.name + ": " + reason +
                        ". Use the shared narrative fallback or review the map.", CreationUiStyles.Caption);
                }
            }
            if (CreationUiStyles.SecondaryButton("Review journey maps"))
            {
                StartCoroutine(LoadAdventureReview(adventure.id));
            }
            if (CreationUiStyles.PrimaryButton("Choose this journey"))
            {
                selectedAdventure = adventure;
                selectedPartySize = adventure.party_size;
                assembledParty = null;
                screen = ClientScreen.Templates;
            }
            GUILayout.EndVertical();
            GUILayout.Space(UiLayout.CurrentDensity.Spacing);
        }

        if (CreationUiStyles.TertiaryButton("Back to creation options"))
        {
            screen = ClientScreen.Templates;
        }
    }

        private IEnumerator LoadJourneyText(AdventureOptionDto adventure, ClientScreen returnScreen)
        {
            string path = "/api/rulesets/" + Uri.EscapeDataString(selectedRuleset.id) +
                "/adventures/" + Uri.EscapeDataString(adventure.id) + "/text";
            yield return SendRequest("GET", path, null, (status, response) => {
                if (!IsSuccess(status))
                {
                    SetError(string.IsNullOrEmpty(response) ? "Unable to load journey text." : response);
                    return;
                }
                AdventureTextDto result = JsonUtility.FromJson<AdventureTextDto>(response);
                if (result == null || result.text == null)
                {
                    SetError("The service returned invalid journey text.");
                    return;
                }
                journeyText = result.text;
                journeyTextComplete = result.complete;
                journeyTextTitle = adventure.title;
                journeyTextOffset = 0;
                journeyTextPreviousOffsets.Clear();
                journeyTextReturnScreen = returnScreen;
                scrollPosition = Vector2.zero;
                screen = ClientScreen.JourneyText;
            });
        }

        private void DrawJourneyText()
        {
            GUILayout.Label(journeyTextTitle ?? "Journey text", CreationUiStyles.Title);
            if (!journeyTextComplete)
            {
                GUILayout.Label(
                    "Only the previously saved description is available. Re-import the original text or PDF for the complete journey.",
                    CreationUiStyles.Status);
            }
            const int pageSize = 3000;
            int length = Mathf.Min(pageSize, journeyText.Length - journeyTextOffset);
            if (journeyTextOffset + length < journeyText.Length && length > 0 &&
                char.IsHighSurrogate(journeyText[journeyTextOffset + length - 1]))
            {
                length--;
            }
            GUILayout.Label(length == 0 ? "No text available." : journeyText.Substring(journeyTextOffset, length), CreationUiStyles.Body);
            GUILayout.Label("Characters " + (journeyText.Length == 0 ? 0 : journeyTextOffset + 1) +
                "-" + (journeyTextOffset + length) + " of " + journeyText.Length, CreationUiStyles.Caption);
            GUILayout.BeginHorizontal();
            bool wasEnabled = GUI.enabled;
            GUI.enabled = wasEnabled && journeyTextOffset > 0;
            if (CreationUiStyles.TertiaryButton("Previous"))
            {
                int previousIndex = journeyTextPreviousOffsets.Count - 1;
                journeyTextOffset = journeyTextPreviousOffsets[previousIndex];
                journeyTextPreviousOffsets.RemoveAt(previousIndex);
                scrollPosition = Vector2.zero;
            }
            GUI.enabled = wasEnabled && journeyTextOffset + length < journeyText.Length;
            if (CreationUiStyles.TertiaryButton("Next"))
            {
                journeyTextPreviousOffsets.Add(journeyTextOffset);
                journeyTextOffset += length;
                scrollPosition = Vector2.zero;
            }
            GUI.enabled = wasEnabled;
            GUILayout.EndHorizontal();
            if (CreationUiStyles.TertiaryButton("Back"))
            {
                screen = journeyTextReturnScreen;
                scrollPosition = Vector2.zero;
            }
        }

    private static bool DeleteItemButton(string tooltip)
    {
        Color previousContentColor = GUI.contentColor;
        GUI.contentColor = new Color(1f, 0.25f, 0.25f);
        bool clicked = CreationUiStyles.TertiaryButton(
            new GUIContent("X", tooltip), GUILayout.Width(44f));
        GUI.contentColor = previousContentColor;
        return clicked;
    }

    private void DrawDeletionModal()
    {
        float width = Mathf.Min(460f, Screen.width - 32f);
        float height = Mathf.Min(200f, Screen.height - 32f);
        Color previousColor = GUI.color;
        GUI.color = new Color(0f, 0f, 0f, 0.65f);
        GUI.DrawTexture(new Rect(0f, 0f, Screen.width, Screen.height), Texture2D.whiteTexture);
        GUI.color = previousColor;
        GUI.Window(
            DeletionWindowId,
            new Rect((Screen.width - width) / 2f, (Screen.height - height) / 2f, width, height),
            DrawDeletionWindow,
            pendingDeleteIsJourney ? "Delete journey?" : "Delete draft?");
    }

    private void DrawDeletionWindow(int windowId)
    {
        GUILayout.Label(
            "Delete " + pendingDeleteName + (pendingDeleteIsJourney ? ", its source PDF and maps?" : "?"),
            CreationUiStyles.Body);
        GUILayout.Label("This cannot be undone.", CreationUiStyles.Caption);
        GUILayout.FlexibleSpace();
        GUILayout.BeginHorizontal();
        if (CreationUiStyles.TertiaryButton("Cancel"))
        {
            pendingDeleteId = "";
        }
        if (CreationUiStyles.TertiaryButton("Delete"))
        {
            string id = pendingDeleteId;
            pendingDeleteId = "";
            StartCoroutine(pendingDeleteIsJourney ? DeleteAdventure(id) : DeleteDraft(id));
        }
        GUILayout.EndHorizontal();
    }

    private IEnumerator DeleteAdventure(string id)
    {
        string path = "/api/rulesets/" + Uri.EscapeDataString(selectedRuleset.id) +
            "/adventures/" + Uri.EscapeDataString(id);
        yield return SendRequest("DELETE", path, null, (status, response) =>
        {
            if (!IsSuccess(status))
            {
                SetError(response);
                return;
            }
            var remaining = new List<AdventureOptionDto>();
            foreach (var adventure in adventures)
            {
                if (adventure != null && adventure.id != id)
                {
                    remaining.Add(adventure);
                }
            }
            adventures = remaining.ToArray();
            if (selectedAdventure != null && selectedAdventure.id == id)
            {
                selectedAdventure = null;
                selectedPartySize = 0;
                assembledParty = null;
            }
        });
    }

    private IEnumerator LoadAdventureReview(string adventureId)
    {
        string path = "/api/rulesets/" + Uri.EscapeDataString(selectedRuleset.id) +
            "/adventures/" + Uri.EscapeDataString(adventureId) + "/review";
        yield return SendRequest("GET", path, null, (status, response) => {
            if (!IsSuccess(status))
            {
                SetError(response);
                return;
            }
            AdventureReviewResponseDto result = JsonUtility.FromJson<AdventureReviewResponseDto>(response);
            if (result == null || result.adventure == null || result.fallback == null)
            {
                SetError("The service returned invalid review data.");
                return;
            }
            selectedBlueprintLocationId = "";
            sceneAssetReadiness = null;
            showBlueprintDetails = false;
            evidenceQuotes.Clear();
            pollingSceneAssetJob = false;
            pollingSceneDraftJob = false;
            UpdateReviewAdventure(result.adventure);
            reviewFallback = result.fallback;
            reviewLocationIndex = 0;
            reviewDestinationIndex = 0;
            screen = ClientScreen.MapReview;
            SelectMapForReview();
        });
    }

    private void SelectMapForReview()
    {
        if (reviewLocationIndex == reviewAdventure.locations.Length)
        {
            reviewMapImageId = "";
            if (reviewMapImage != null)
            {
                Destroy(reviewMapImage);
                reviewMapImage = null;
            }
            return;
        }
        AdventureLocationDto location = reviewAdventure.locations[reviewLocationIndex];
        MapGridDto grid = location.grid;
        MapGridHintDto hint = location.grid_hint;
        int[] bounds = grid != null ? grid.bounds : hint != null ? hint.bounds : null;
        reviewGridFields[0] = (grid != null ? grid.width : hint != null ? hint.width : 1).ToString();
        reviewGridFields[1] = (grid != null ? grid.height : hint != null ? hint.height : 1).ToString();
        for (int i = 0; i < 4; i++)
        {
            int fallback = i == 2 ? location.source.width : i == 3 ? location.source.height : 0;
            reviewGridFields[i + 2] = (bounds != null && bounds.Length == 4 ? bounds[i] : fallback).ToString();
        }
        reviewMapImageId = "";
        if (reviewMapImage != null)
        {
            Destroy(reviewMapImage);
            reviewMapImage = null;
        }
        StartCoroutine(LoadReviewMapImage(location.id));
    }

    private IEnumerator LoadReviewMapImage(string locationId)
    {
        string path = "/api/rulesets/" + Uri.EscapeDataString(selectedRuleset.id) +
            "/adventures/" + Uri.EscapeDataString(reviewAdventure.id) +
            "/locations/" + Uri.EscapeDataString(locationId) + "/image";
        using (UnityWebRequest request = UnityWebRequest.Get(apiBaseUrl + path))
        {
            yield return request.SendWebRequest();
            if (request.result != UnityWebRequest.Result.Success)
            {
                SetError("Unable to load map image: " + request.error);
                yield break;
            }
            if (string.IsNullOrEmpty(request.GetResponseHeader("Content-Type")) ||
                !request.GetResponseHeader("Content-Type").StartsWith("image/", StringComparison.OrdinalIgnoreCase))
            {
                SetError("The service returned a non-image map response.");
                yield break;
            }
            var texture = new Texture2D(2, 2, TextureFormat.RGBA32, false);
            if (!ImageConversion.LoadImage(texture, request.downloadHandler.data, false))
            {
                Destroy(texture);
                SetError("The map image could not be decoded.");
                yield break;
            }
            if (screen != ClientScreen.MapReview || reviewLocationIndex >= reviewAdventure.locations.Length ||
                reviewAdventure.locations[reviewLocationIndex].id != locationId)
            {
                Destroy(texture);
                yield break;
            }
            reviewMapImage = texture;
            reviewMapImageId = locationId;
        }
    }

    private void DrawMapReview()
    {
        if (reviewAdventure == null || reviewAdventure.locations == null || reviewFallback == null)
        {
            GUILayout.Label("No map candidates are available.", CreationUiStyles.Body);
            return;
        }
        GUILayout.Label("Review journey maps", CreationUiStyles.Title);
        if (CreationUiStyles.SecondaryButton("Read journey text"))
        {
            StartCoroutine(LoadJourneyText(reviewAdventure, ClientScreen.MapReview));
        }
        DrawAnalysisPipeline();
        if (!reviewAdventure.has_text_source && reviewAdventure.map_analysis != null)
        {
            foreach (string warning in reviewAdventure.map_analysis.warnings ?? new string[0])
            {
                GUILayout.Label(warning, CreationUiStyles.Caption);
            }
            GUILayout.Label(
                reviewAdventure.map_analysis.has_pdf_source
                    ? "The original PDF is saved locally for map analysis."
                    : "Select the original journey PDF to retry map analysis.",
                CreationUiStyles.Caption);
            if (CreationUiStyles.SecondaryButton("Retry map analysis"))
            {
                if (reviewAdventure.map_analysis.has_pdf_source)
                {
                    StartCoroutine(RetryJourneyMapAnalysis("{}"));
                }
                else
                {
                    errorMessage = "";
#if UNITY_WEBGL && !UNITY_EDITOR
                    OpenAdventurePdfPicker(gameObject.name, "OnJourneyRetryPdfSelected");
#else
                    SetError("PDF upload is available in the WebGL build.");
#endif
                }
            }
        }
        foreach (AdventureLocationDto item in reviewAdventure.locations)
        {
            GUILayout.Label(item.name + " - " + item.status, CreationUiStyles.Caption);
        }
        GUILayout.BeginHorizontal();
        if (CreationUiStyles.SecondaryButton("Previous map"))
        {
            reviewLocationIndex = (reviewLocationIndex + reviewAdventure.locations.Length) %
                (reviewAdventure.locations.Length + 1);
            SelectMapForReview();
        }
        if (CreationUiStyles.SecondaryButton("Next map"))
        {
            reviewLocationIndex = (reviewLocationIndex + 1) % (reviewAdventure.locations.Length + 1);
            SelectMapForReview();
        }
        GUILayout.EndHorizontal();
        if (reviewLocationIndex == reviewAdventure.locations.Length)
        {
            DrawNarrativeReview();
            DrawReviewSaveControls();
            return;
        }
        AdventureLocationDto location = reviewAdventure.locations[reviewLocationIndex];
        GUILayout.Label(location.name + " - page " + location.source.page, CreationUiStyles.Section);
        if (!string.IsNullOrEmpty(location.issue))
        {
            GUILayout.Label(location.issue, CreationUiStyles.Caption);
        }
        DrawMapPreview(location);
        GUILayout.Label("Grid columns, rows, left, top, right, bottom (source pixels)", CreationUiStyles.Body);
        GUILayout.BeginHorizontal();
        for (int i = 0; i < reviewGridFields.Length; i++)
        {
            reviewGridFields[i] = GUILayout.TextField(reviewGridFields[i] ?? "", GUILayout.Width(60f));
        }
        GUILayout.EndHorizontal();
        if (CreationUiStyles.SecondaryButton("Apply grid dimensions and bounds"))
        {
            ReplaceReviewGrid(location);
        }
        GUILayout.Label("Paint tile type, then click the source preview", CreationUiStyles.Body);
        GUILayout.BeginHorizontal();
        foreach (string kind in new[] { "floor", "wall", "door", "water", "obstacle", "void" })
        {
            if (GUILayout.Button(kind == reviewPaintKind ? "[" + kind + "]" : kind))
            {
                reviewPaintKind = kind;
            }
        }
        GUILayout.EndHorizontal();
        GUILayout.Label("Entry tile: " + (location.entry_anchor == null
            ? "not set"
            : location.entry_anchor.x + ", " + location.entry_anchor.y), CreationUiStyles.Caption);
        GUILayout.Label("Select the entry tool and click a walkable tile.", CreationUiStyles.Caption);
        if (CreationUiStyles.SecondaryButton(reviewPaintKind == "entry" ? "[Entry tool]" : "Entry tool"))
        {
            reviewPaintKind = "entry";
        }
        GUILayout.BeginHorizontal();
        if (CreationUiStyles.SecondaryButton("Accept map"))
        {
            if (location.grid == null || location.grid.cells == null || location.grid.cells.Length == 0)
            {
                SetError("Define a complete grid before accepting this map.");
            }
            else
            {
                location.status = "accepted";
            }
        }
        if (CreationUiStyles.SecondaryButton("Reject map"))
        {
            location.status = "rejected";
        }
        if (CreationUiStyles.SecondaryButton("Use as starting location"))
        {
            reviewAdventure.starting_location = location.id;
        }
        GUILayout.EndHorizontal();
        GUILayout.Label("Starting location: " +
            (reviewAdventure.starting_location == location.id ? location.name : reviewAdventure.starting_location),
            CreationUiStyles.Caption);
        DrawMapLinks(location);
        DrawReviewSaveControls();
    }

    private void DrawAnalysisPipeline()
    {
        GUILayout.Label("Journey analysis and scene", CreationUiStyles.Section);
        AdventureAnalysisStagesDto stages = reviewAdventure.analysis_stages;
        if (stages == null)
        {
            if (reviewAdventure.has_text_source)
            {
                if (CreationUiStyles.SecondaryButton("Generate 2D blueprint from text"))
                {
                    reviewAdventure.analysis_stages = new AdventureAnalysisStagesDto();
                    StartCoroutine(RetryJourneyAnalysisStage("text-blueprint", "blueprint"));
                }
            }
            else
            {
                GUILayout.Label("No staged PDF analysis is available for this journey.", CreationUiStyles.Caption);
            }
            return;
        }

        if (!reviewAdventure.has_text_source && reviewAdventure.map_analysis != null)
        {
            DrawAnalysisStage(
                "Text extraction", "extraction", "extraction", stages.extraction, "Retry text extraction");
            DrawImageAnalysisStage(stages.image_analysis, stages.blueprint);
        }
        DrawTextAnalysisStage(stages.text_analysis);
        DrawNarrativeAnalysisStages(stages);
        DrawBlueprintAnalysisStage(stages.blueprint, stages.extraction);

        SceneBlueprintDto blueprint = stages.blueprint != null ? stages.blueprint.result : null;
        if (blueprint == null)
        {
            return;
        }
        if (CreationUiStyles.SecondaryButton(showBlueprintDetails ? "Hide blueprint" : "Inspect blueprint"))
        {
            showBlueprintDetails = !showBlueprintDetails;
        }
        if (showBlueprintDetails)
        {
            DrawBlueprintDetails(blueprint);
        }

        GUILayout.Label("Choose a blueprint location for scene readiness and generation.", CreationUiStyles.Body);
        foreach (BlueprintLocationDto location in blueprint.locations ?? new BlueprintLocationDto[0])
        {
            GUILayout.BeginHorizontal();
            GUILayout.Label(location.name + " (" + (location.components ?? new BlueprintComponentDto[0]).Length +
                " components)", CreationUiStyles.Caption);
            if (CreationUiStyles.SecondaryButton(
                selectedBlueprintLocationId == location.id ? "Selected" : "Select"))
            {
                selectedBlueprintLocationId = location.id;
                sceneAssetReadiness = null;
                StartCoroutine(LoadSceneAssetReadiness(location.id));
            }
            GUILayout.EndHorizontal();
        }

        if (!string.IsNullOrEmpty(selectedBlueprintLocationId))
        {
            if (!pollingSceneAssetJob && reviewAdventure.asset_generation != null &&
                reviewAdventure.asset_generation.status == "running" &&
                !string.IsNullOrEmpty(reviewAdventure.asset_generation.job_id))
            {
                pollingSceneAssetJob = true;
                StartCoroutine(PollSceneAssetGeneration(
                    reviewAdventure.asset_generation.location_id,
                    reviewAdventure.asset_generation.job_id));
            }
            if (!pollingSceneDraftJob && reviewAdventure.scene_generation != null &&
                reviewAdventure.scene_generation.status == "running" &&
                !string.IsNullOrEmpty(reviewAdventure.scene_generation.job_id))
            {
                pollingSceneDraftJob = true;
                StartCoroutine(PollSceneDraftGeneration(reviewAdventure.scene_generation.job_id));
            }
            DrawSceneAssetWorkflow();
            DrawSceneDraftWorkflow();
        }
        DrawLocationSceneStatus();
    }

    private void DrawNarrativeAnalysisStages(AdventureAnalysisStagesDto stages)
    {
        if (!pollingRegenerationJob && CreationUiStyles.SecondaryButton("Regenerate all drafts"))
        {
            StartCoroutine(StartRegeneration("stage", "", true));
        }
        DrawNarrativeStage("Metadata and objectives", "narrative_metadata", stages.narrative_metadata);
        DrawNarrativeStage("Locations and aliases", "narrative_locations", stages.narrative_locations);
        DrawNarrativeStage("NPCs and encounters", "narrative_entities", stages.narrative_entities);
        DrawNarrativeStage(
            "Location environmental evidence",
            "narrative_location_evidence",
            stages.narrative_location_evidence);
        DrawNarrativeStage("Cross-reference relationships", "narrative_relationships", stages.narrative_relationships);
    }

    private void DrawNarrativeStage(string label, string stageName, NarrativeStageDto stage)
    {
        string status = stage == null || string.IsNullOrEmpty(stage.status) ? "unavailable" : stage.status;
        GUILayout.BeginHorizontal();
        GUILayout.Label(label + ": " + status, CreationUiStyles.Caption);
        bool canRetry = stage != null && (status == "failed" || status == "pending");
        if (canRetry && CreationUiStyles.SecondaryButton(
            status == "failed" ? "Retry " + label : "Run " + label))
        {
            StartCoroutine(RetryJourneyAnalysisStage(
                "narrative/" + stageName + "/retry", stageName));
        }
        if (stage != null && status != "unavailable" && !pollingRegenerationJob &&
            CreationUiStyles.SecondaryButton("Regenerate"))
        {
            StartCoroutine(StartRegeneration("stage", stageName, false));
        }
        GUILayout.EndHorizontal();
        if (stage != null && stage.depends_on != null && stage.depends_on.Length > 0)
        {
            GUILayout.Label(
                "Prerequisites: " + string.Join(", ", stage.depends_on),
                CreationUiStyles.Caption);
        }
        if (stage != null && !string.IsNullOrEmpty(stage.error))
        {
            GUILayout.Label("Blocked or failed: " + stage.error, CreationUiStyles.Caption);
        }
        foreach (string warning in stage != null ? stage.warnings ?? new string[0] : new string[0])
        {
            GUILayout.Label("Warning: " + warning, CreationUiStyles.Caption);
        }
    }

    private void DrawLocationSceneStatus()
    {
        if (reviewAdventure.location_scene_status == null ||
            reviewAdventure.location_scene_status.Length == 0)
        {
            return;
        }
        GUILayout.Label("Per-location scene status", CreationUiStyles.Section);
        foreach (LocationSceneStatusDto location in reviewAdventure.location_scene_status)
        {
            string status = string.IsNullOrEmpty(location.status) ? "not started" : location.status;
            GUILayout.Label(
                location.location_name + ": " + status +
                (string.IsNullOrEmpty(location.error) ? "" : " - " + location.error),
                CreationUiStyles.Caption);
            foreach (string warning in location.warnings ?? new string[0])
            {
                GUILayout.Label("Warning: " + warning, CreationUiStyles.Caption);
            }
        }
    }

    private void DrawAnalysisStage(
        string label, string route, string stageName, AnalysisStageDto stage, string actionLabel)
    {
        string status = stage == null || string.IsNullOrEmpty(stage.status) ? "not started" : stage.status;
        DrawAnalysisStageControls(label, route, stageName, status,
            stage != null ? stage.error : "", actionLabel, allowComplete: false);
    }

    private void DrawImageAnalysisStage(
        ImageAnalysisStageDto stage, BlueprintStageDto blueprint)
    {
        string status = stage == null || string.IsNullOrEmpty(stage.status) ? "not started" : stage.status;
        bool hasTextBlueprint = blueprint != null && blueprint.result != null;
        string actionLabel = status == "complete" && hasTextBlueprint
            ? "Update blueprint with images/maps"
            : status == "failed" ? "Retry image/map analysis" : "Analyze images/maps";
        DrawAnalysisStageControls(
            "Image/map analysis", "image-analysis", "image_analysis", status,
            stage != null ? stage.error : "", actionLabel, allowComplete: hasTextBlueprint);
        foreach (ImageAnalysisPageDto page in stage != null
            ? stage.result ?? new ImageAnalysisPageDto[0] : new ImageAnalysisPageDto[0])
        {
            if (!string.IsNullOrEmpty(page.model))
            {
                GUILayout.Label("Page " + page.page + " image model: " +
                    FormatModelProvenance(page.provider, page.model),
                    CreationUiStyles.Caption);
            }
        }
    }

    private void DrawTextAnalysisStage(TextAnalysisStageDto stage)
    {
        string status = stage == null || string.IsNullOrEmpty(stage.status) ? "not started" : stage.status;
        GUILayout.Label("Qwen3 text analysis: " + status, CreationUiStyles.Caption);
        if (stage != null && !string.IsNullOrEmpty(stage.error))
        {
            GUILayout.Label(stage.error, CreationUiStyles.Caption);
        }
        foreach (TextAnalysisChunkDto chunk in stage != null && stage.result != null
            ? stage.result.chunks ?? new TextAnalysisChunkDto[0] : new TextAnalysisChunkDto[0])
        {
            if (!string.IsNullOrEmpty(chunk.model))
            {
                GUILayout.Label("Document section at offset " + chunk.start + " text model: " +
                    FormatModelProvenance(chunk.provider, chunk.model),
                    CreationUiStyles.Caption);
            }
        }
        DrawTextEvidenceReview(stage);
    }

    private void DrawTextEvidenceReview(TextAnalysisStageDto stage)
    {
        if (stage == null || stage.result == null)
        {
            return;
        }
        int remaining = 0;
        foreach (TextAnalysisChunkDto chunk in stage.result.chunks ?? new TextAnalysisChunkDto[0])
        {
            foreach (RejectedTextObservationDto item in chunk.rejected_observations ?? new RejectedTextObservationDto[0])
            {
                if (item.status != "pending")
                {
                    continue;
                }
                remaining++;
                GUILayout.Label("Unsupported observation: " + item.observation_display, CreationUiStyles.Body);
                GUILayout.Label("Reason: " + item.reason, CreationUiStyles.Caption);
                string pages = "";
                foreach (TextEvidencePageRangeDto range in chunk.page_ranges ?? new TextEvidencePageRangeDto[0])
                {
                    pages += (pages.Length > 0 ? ", " : "") + (range.page > 0 ? "page " + range.page : "journey text");
                }
                GUILayout.Label("Source (" + pages + ", offsets " + chunk.start + "-" + chunk.end + "):",
                    CreationUiStyles.Caption);
                GUILayout.Label(chunk.passage ?? "", CreationUiStyles.Body);
                string quote;
                if (!evidenceQuotes.TryGetValue(item.id, out quote))
                {
                    quote = "";
                }
                GUILayout.Label("Exact replacement quote:", CreationUiStyles.Caption);
                evidenceQuotes[item.id] = GUILayout.TextArea(quote, GUILayout.MinHeight(45));
                bool enabled = GUI.enabled;
                GUI.enabled = enabled && !reviewingTextEvidence;
                GUILayout.BeginHorizontal();
                if (CreationUiStyles.SecondaryButton("Validate corrected quote"))
                {
                    StartCoroutine(ReviewTextEvidence(item.id, stage.result.analysis_revision,
                        "correct", evidenceQuotes[item.id]));
                }
                if (CreationUiStyles.SecondaryButton("Discard unsupported observation"))
                {
                    StartCoroutine(ReviewTextEvidence(item.id, stage.result.analysis_revision, "discard", null));
                }
                GUILayout.EndHorizontal();
                GUI.enabled = enabled;
            }
        }
        if (remaining > 0)
        {
            GUILayout.Label(remaining + " unsupported observation(s) still require review.",
                CreationUiStyles.Caption);
        }
        else if (stage.status == "failed" && !string.IsNullOrEmpty(stage.error) &&
            stage.error.Contains("unsupported source evidence") &&
            string.IsNullOrEmpty(stage.result.analysis_revision))
        {
            GUILayout.Label("Older analysis did not save review details. Retry text analysis to recover them.",
                CreationUiStyles.Caption);
            if (!reviewingTextEvidence && CreationUiStyles.SecondaryButton("Retry text analysis for evidence review"))
            {
                StartCoroutine(RetryJourneyAnalysisStage("text-analysis", "blueprint"));
            }
        }
    }

    private IEnumerator ReviewTextEvidence(string id, string revision, string action, string quote)
    {
        if (reviewAdventure == null || selectedRuleset == null || reviewingTextEvidence)
        {
            yield break;
        }
        reviewingTextEvidence = true;
        string body = action == "correct"
            ? JsonUtility.ToJson(new EvidenceCorrectionRequestDto {
                id = id, source_revision = reviewAdventure.source_revision,
                analysis_revision = revision, action = action, quote = quote })
            : JsonUtility.ToJson(new EvidenceDiscardRequestDto {
                id = id, source_revision = reviewAdventure.source_revision,
                analysis_revision = revision, action = action });
        yield return SendRequest("POST", JourneyAnalysisPath() + "/evidence-review", body, (status, response) => {
            if (!IsSuccess(status))
            {
                SetError(response);
                return;
            }
            AdventureRecordResponseDto result = JsonUtility.FromJson<AdventureRecordResponseDto>(response);
            if (result == null || result.adventure == null)
            {
                SetError("The service returned invalid evidence review results.");
                return;
            }
            evidenceQuotes.Remove(id);
            UpdateReviewAdventure(result.adventure);
            sceneAssetReadiness = null;
        });
        reviewingTextEvidence = false;
    }

    private void DrawBlueprintAnalysisStage(
        BlueprintStageDto stage, AnalysisStageDto extractionStage)
    {
        string status = stage == null || string.IsNullOrEmpty(stage.status) ? "pending" : stage.status;
        bool textReady = extractionStage != null &&
            (extractionStage.status == "complete" || extractionStage.status == "failed");
        textReady = textReady || (reviewAdventure.has_text_source &&
            (extractionStage == null || string.IsNullOrEmpty(extractionStage.status)));
        string actionLabel = status == "failed"
            ? "Retry text blueprint generation"
            : "Generate 2D blueprint from text";
        DrawAnalysisStageControls(
            "2D blueprint", "text-blueprint", "blueprint", status,
            stage != null ? stage.error : "", actionLabel,
            allowComplete: true, requireTextAnalysis: true, textReady: textReady);
        BlueprintModelProvenanceDto provenance = stage != null && stage.result != null &&
            stage.result.layout != null ? stage.result.layout.provenance : null;
        if (provenance != null && !string.IsNullOrEmpty(provenance.model))
        {
            GUILayout.Label("2D layout model: " +
                FormatModelProvenance(provenance.provider, provenance.model), CreationUiStyles.Caption);
        }
    }

    private static string FormatModelProvenance(string provider, string model)
    {
        if (string.IsNullOrEmpty(provider))
        {
            return model;
        }
        return string.IsNullOrEmpty(model) ? provider : provider + " / " + model;
    }

    private void DrawAnalysisStageControls(
        string label, string route, string stageName, string status, string stageError,
        string actionLabel, bool allowComplete, bool requireTextAnalysis = false, bool textReady = true)
    {
        GUILayout.BeginHorizontal();
        GUILayout.Label(label + ": " + status, CreationUiStyles.Caption);
        bool hasPdfSource = reviewAdventure.map_analysis != null &&
            reviewAdventure.map_analysis.has_pdf_source;
        bool hasSource = hasPdfSource || (stageName == "blueprint" && reviewAdventure.has_text_source);
        bool stageCanRun = status == "failed" || status == "pending" ||
            (allowComplete && status == "complete");
        if (stageCanRun && (textReady || !requireTextAnalysis) &&
            hasSource &&
            CreationUiStyles.SecondaryButton(actionLabel))
        {
            StartCoroutine(RetryJourneyAnalysisStage(route, stageName));
        }
        GUILayout.EndHorizontal();
        if (stageCanRun && !hasSource)
        {
            GUILayout.Label("Select the original PDF before running this stage.", CreationUiStyles.Caption);
        }
        if (requireTextAnalysis && !textReady)
        {
            GUILayout.Label("Extract PDF text before generating the text blueprint.",
                CreationUiStyles.Caption);
        }
        if (!string.IsNullOrEmpty(stageError))
        {
            GUILayout.Label(stageError, CreationUiStyles.Caption);
        }
    }

    private IEnumerator RetryJourneyAnalysisStage(string route, string stageName)
    {
        if (reviewAdventure == null || selectedRuleset == null)
        {
            SetError("Open a journey before retrying analysis.");
            yield break;
        }
        BlueprintStageDto blueprintStage = null;
        if (reviewAdventure.analysis_stages == null)
        {
            SetError("This journey has no staged analysis record.");
            yield break;
        }
        if (stageName == "blueprint")
        {
            if (reviewAdventure.analysis_stages.blueprint == null)
            {
                reviewAdventure.analysis_stages.blueprint = new BlueprintStageDto();
            }
            blueprintStage = reviewAdventure.analysis_stages.blueprint;
            blueprintStage.status = "running";
            blueprintStage.error = "";
            SetAnalysisStageState("text_analysis", "running", "");
        }
        else
        {
            SetAnalysisStageState(stageName, "running", "");
        }
        string path = JourneyAnalysisPath() + "/" + route;
        bool failed = false;
        yield return SendRequest("POST", path, "{}", (status, response) => {
            if (!IsSuccess(status))
            {
                failed = true;
                SetAnalysisStageState(stageName, "failed", response);
                if (stageName == "blueprint")
                {
                    SetAnalysisStageState("text_analysis", "failed", response);
                }
                if (blueprintStage != null)
                {
                    blueprintStage.status = "failed";
                    blueprintStage.error = response;
                }
                SetError(response);
                return;
            }
            AdventureRecordResponseDto result = JsonUtility.FromJson<AdventureRecordResponseDto>(response);
            if (result == null || result.adventure == null)
            {
                failed = true;
                SetAnalysisStageState(
                    stageName, "failed", "The service returned invalid analysis results.");
                if (stageName == "blueprint")
                {
                    SetAnalysisStageState(
                        "text_analysis", "failed", "The service returned invalid analysis results.");
                }
                if (blueprintStage != null)
                {
                    blueprintStage.status = "failed";
                    blueprintStage.error = "The service returned invalid analysis results.";
                }
                SetError("The service returned invalid analysis results.");
                return;
            }
            UpdateReviewAdventure(result.adventure);
        });
        if (!failed)
        {
            sceneAssetReadiness = null;
        }
    }

    private void SetAnalysisStageState(string stageName, string status, string error)
    {
        if (reviewAdventure == null || reviewAdventure.analysis_stages == null)
        {
            return;
        }
        if (stageName == "extraction" && reviewAdventure.analysis_stages.extraction != null)
        {
            reviewAdventure.analysis_stages.extraction.status = status;
            reviewAdventure.analysis_stages.extraction.error = error;
        }
        else if (stageName == "image_analysis" && reviewAdventure.analysis_stages.image_analysis != null)
        {
            reviewAdventure.analysis_stages.image_analysis.status = status;
            reviewAdventure.analysis_stages.image_analysis.error = error;
        }
        else if (stageName == "text_analysis" && reviewAdventure.analysis_stages.text_analysis != null)
        {
            reviewAdventure.analysis_stages.text_analysis.status = status;
            reviewAdventure.analysis_stages.text_analysis.error = error;
        }
        else
        {
            NarrativeStageDto stage = null;
            if (stageName == "narrative_metadata") stage = reviewAdventure.analysis_stages.narrative_metadata;
            else if (stageName == "narrative_locations") stage = reviewAdventure.analysis_stages.narrative_locations;
            else if (stageName == "narrative_entities") stage = reviewAdventure.analysis_stages.narrative_entities;
            else if (stageName == "narrative_location_evidence")
                stage = reviewAdventure.analysis_stages.narrative_location_evidence;
            else if (stageName == "narrative_relationships")
                stage = reviewAdventure.analysis_stages.narrative_relationships;
            if (stage != null)
            {
                stage.status = status;
                stage.error = error;
            }
        }
    }

    private void DrawBlueprintDetails(SceneBlueprintDto blueprint)
    {
        GUILayout.Label("Blueprint revision: " + blueprint.revision +
            (blueprint.partial ? " (partial)" : ""), CreationUiStyles.Caption);
        DrawBlueprintLayout(blueprint.layout, blueprint.locations);
        foreach (string error in blueprint.errors ?? new string[0])
        {
            GUILayout.Label("Analysis note: " + error, CreationUiStyles.Caption);
        }
        foreach (BlueprintLocationDto location in blueprint.locations ?? new BlueprintLocationDto[0])
        {
            GUILayout.Label(location.name, CreationUiStyles.Section);
            foreach (BlueprintComponentDto component in location.components ?? new BlueprintComponentDto[0])
            {
                GUILayout.Label(component.kind + ": " + component.description +
                    " (" + component.certainty + ")", CreationUiStyles.Body);
                foreach (BlueprintEvidenceDto evidence in component.evidence ?? new BlueprintEvidenceDto[0])
                {
                    string source = (evidence.page > 0 ? "Page " + evidence.page : "Journey text") +
                        " / " + evidence.stage;
                    if (!string.IsNullOrEmpty(evidence.quote))
                    {
                        source += ": " + evidence.quote;
                    }
                    GUILayout.Label(source, CreationUiStyles.Caption);
                }
            }
            foreach (BlueprintConflictDto conflict in location.conflicts ?? new BlueprintConflictDto[0])
            {
                GUILayout.Label("Potential conflict: " + conflict.reason, CreationUiStyles.Caption);
            }
        }
        foreach (BlueprintComponentDto component in blueprint.unassigned ?? new BlueprintComponentDto[0])
        {
            GUILayout.Label("Unassigned: " + component.kind + ": " + component.description, CreationUiStyles.Caption);
        }
    }

    private void DrawBlueprintLayout(BlueprintLayoutDto layout, BlueprintLocationDto[] locations)
    {
        GUILayout.Label("2D adventure blueprint (space squares only; not a playable tactical map)",
            CreationUiStyles.Section);
        if (layout == null || layout.width <= 0 || layout.height <= 0)
        {
            GUILayout.Label("No spatial overview is available yet.", CreationUiStyles.Caption);
            return;
        }
        GUILayout.Label(layout.status == "generated"
            ? "Space positions and connections are inferred proposals."
            : "Arrangement and connections are unknown; squares are listed for display only.",
            CreationUiStyles.Caption);
        for (int y = 0; y < layout.height; y++)
        {
            GUILayout.BeginHorizontal();
            for (int x = 0; x < layout.width; x++)
            {
                BlueprintSpaceDto space = null;
                foreach (BlueprintSpaceDto candidate in layout.spaces ?? new BlueprintSpaceDto[0])
                {
                    if (candidate.x == x && candidate.y == y)
                    {
                        space = candidate;
                        break;
                    }
                }
                string label = "";
                if (space != null)
                {
                    foreach (BlueprintLocationDto location in locations ?? new BlueprintLocationDto[0])
                    {
                        if (location.id == space.location_id)
                        {
                            label = location.name + "\n" + space.certainty;
                            break;
                        }
                    }
                }
                GUILayout.Box(label, GUILayout.Width(76f), GUILayout.Height(52f));
            }
            GUILayout.EndHorizontal();
        }
        foreach (BlueprintConnectionDto connection in layout.connections ?? new BlueprintConnectionDto[0])
        {
            GUILayout.Label("Inferred connection: " + connection.from_location_id +
                " -> " + connection.to_location_id, CreationUiStyles.Caption);
        }
    }

    private void DrawSceneAssetWorkflow()
    {
        GUILayout.Label("Visual asset readiness", CreationUiStyles.Section);
        if (sceneAssetReadiness == null)
        {
            if (CreationUiStyles.SecondaryButton("Check asset readiness"))
            {
                StartCoroutine(LoadSceneAssetReadiness(selectedBlueprintLocationId));
            }
        }
        else
        {
            GUILayout.Label("Asset availability is separate from the 2D space squares.",
                CreationUiStyles.Caption);
            foreach (string blocker in sceneAssetReadiness.blockers ?? new string[0])
            {
                GUILayout.Label("Blocked: " + blocker, CreationUiStyles.Caption);
            }
            foreach (SceneAssetMatchDto match in sceneAssetReadiness.matches ?? new SceneAssetMatchDto[0])
            {
                string assetName = string.IsNullOrEmpty(match.name) ? match.resource : match.name;
                GUILayout.Label("Available " + match.asset_id + ": " + assetName, CreationUiStyles.Caption);
            }
            foreach (MissingSceneAssetDto missing in sceneAssetReadiness.unresolved ?? new MissingSceneAssetDto[0])
            {
                GUILayout.Label("Missing " + missing.kind + ": " + missing.description, CreationUiStyles.Caption);
            }
            GUILayout.Label(sceneAssetReadiness.ready ? "All visual components are ready." :
                "Playable 3D tactical-map generation remains blocked until readiness passes.",
                CreationUiStyles.Status);
        }

        SceneAssetGenerationDto generation = reviewAdventure.asset_generation;
        if (generation != null)
        {
            GUILayout.Label("Asset proposals: " + (generation.status ?? "not started") +
                (string.IsNullOrEmpty(generation.error) ? "" : " - " + generation.error),
                CreationUiStyles.Caption);
            var proposals = generation.proposals ?? new SceneAssetProposalDto[0];
            for (int i = 0; i < proposals.Length; i++)
            {
                SceneAssetProposalDto proposal = proposals[i];
                GUILayout.BeginHorizontal();
                GUILayout.Label(proposal.name + " (" + proposal.status + ")", CreationUiStyles.Caption);
                if (CreationUiStyles.SecondaryButton("Preview"))
                {
                    OpenAssetPreviewModal(i);
                }
                if (!pollingRegenerationJob && CreationUiStyles.SecondaryButton("Regenerate"))
                {
                    StartCoroutine(StartRegeneration("asset", proposal.proposal_id, false));
                }
                if (proposal.status == "draft")
                {
                    if (CreationUiStyles.SecondaryButton("Accept"))
                    {
                        StartCoroutine(ReviewSceneAssetProposal(proposal.proposal_id, "accept"));
                    }
                    if (CreationUiStyles.SecondaryButton("Reject"))
                    {
                        StartCoroutine(ReviewSceneAssetProposal(proposal.proposal_id, "reject"));
                    }
                }
                GUILayout.EndHorizontal();
            }
            if (proposals.Length > 0 && !pollingRegenerationJob &&
                CreationUiStyles.SecondaryButton("Regenerate all asset drafts"))
            {
                StartCoroutine(StartRegeneration("asset", "", true));
            }
            if (generation.status == "failed")
            {
                GUILayout.Label("Generation failed: " + (string.IsNullOrEmpty(generation.error) ? "Asset generation failed." : generation.error), CreationUiStyles.Status);
                if (CreationUiStyles.SecondaryButton("Retry asset generation"))
                {
                    StartCoroutine(StartSceneAssetGeneration(selectedBlueprintLocationId));
                }
            }
        }
        bool hasMissing = sceneAssetReadiness != null && sceneAssetReadiness.unresolved != null &&
            sceneAssetReadiness.unresolved.Length > 0;
        BlueprintStageDto blueprintStage = reviewAdventure.analysis_stages != null
            ? reviewAdventure.analysis_stages.blueprint : null;
        bool blueprintComplete = blueprintStage != null && blueprintStage.status == "complete" &&
            blueprintStage.result != null && !blueprintStage.result.partial;
        if (hasMissing && blueprintComplete && (generation == null || generation.status != "running") &&
            CreationUiStyles.SecondaryButton("Generate missing visual assets"))
        {
            StartCoroutine(StartSceneAssetGeneration(selectedBlueprintLocationId));
        }
    }

    private IEnumerator LoadSceneAssetReadiness(string locationId)
    {
        if (selectedRuleset == null || reviewAdventure == null)
        {
            yield break;
        }
        string path = JourneyAnalysisPath() + "/readiness";
        var body = new SceneAssetReadinessRequestDto { location_id = locationId };
        yield return SendRequest("POST", path, JsonUtility.ToJson(body), (status, response) => {
            if (!IsSuccess(status))
            {
                SetError(response);
                return;
            }
            sceneAssetReadiness = JsonUtility.FromJson<SceneAssetReadinessDto>(response);
            if (sceneAssetReadiness == null)
            {
                SetError("The service returned invalid scene readiness data.");
            }
        });
    }

    private IEnumerator StartRegeneration(string targetKind, string targetId, bool allDrafts)
    {
        if (reviewAdventure == null || selectedRuleset == null)
        {
            SetError("Open a journey before regenerating content.");
            yield break;
        }
        string sourceRevision = reviewAdventure.source_revision ?? "";
        string body;
        if (allDrafts)
        {
            body = "{\"target_kind\":\"" + targetKind +
                "\",\"source_revision\":\"" + sourceRevision + "\",\"all_drafts\":true}";
        }
        else
        {
            body = JsonUtility.ToJson(new RegenerationRequestDto {
                target_kind = targetKind,
                target_id = targetId,
                source_revision = sourceRevision,
                all_drafts = false,
            });
        }
        RegenerationJobDto started = null;
        yield return SendRequest("POST", JourneyAnalysisPath() + "/regeneration/jobs", body,
            (status, response) => {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }
                started = JsonUtility.FromJson<RegenerationJobDto>(response);
            });
        if (started == null || string.IsNullOrEmpty(started.job_id))
        {
            if (string.IsNullOrEmpty(errorMessage))
            {
                SetError("The service returned an invalid regeneration job.");
            }
            yield break;
        }
        regenerationJobId = started.job_id;
        regenerationStatus = "running";
        regenerationError = "";
        pollingRegenerationJob = true;
        yield return PollRegenerationJob(started.job_id);
    }

    private IEnumerator PollRegenerationJob(string jobId)
    {
        string path = JourneyAnalysisPath() + "/regeneration/jobs/" +
            Uri.EscapeDataString(jobId);
        while (true)
        {
            yield return new WaitForSecondsRealtime(MapAnalysisPollIntervalSeconds);
            RegenerationJobDto result = null;
            bool requestFailed = false;
            yield return SendRequest("GET", path, null, (status, response) => {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    requestFailed = true;
                    return;
                }
                result = JsonUtility.FromJson<RegenerationJobDto>(response);
            });
            if (requestFailed)
            {
                continue;
            }
            if (result == null || string.IsNullOrEmpty(result.status))
            {
                SetError("The service returned an invalid regeneration status.");
                continue;
            }
            regenerationStatus = result.status;
            regenerationError = result.error ?? "";
            if (result.targets != null)
            {
                foreach (RegenerationTargetDto target in result.targets)
                {
                    if (target.status == "failed" || target.status == "stale")
                    {
                        regenerationError = target.target_id + ": " + target.error;
                    }
                }
            }
            if (result.status == "running")
            {
                continue;
            }
            pollingRegenerationJob = false;
            if (result.status == "failed")
            {
                SetError(string.IsNullOrEmpty(regenerationError) ?
                    "Regeneration failed." : regenerationError);
            }
            else if (result.status != "complete")
            {
                SetError("The service returned an invalid regeneration status.");
            }
            else
            {
                yield return LoadAdventureReview(reviewAdventure.id);
            }
            yield break;
        }
    }

    private IEnumerator StartSceneAssetGeneration(string locationId)
    {
        if (reviewAdventure == null || selectedRuleset == null)
        {
            yield break;
        }
        SceneAssetJobDto started = null;
        yield return SendRequest("POST", JourneyAnalysisPath() + "/assets/jobs",
            JsonUtility.ToJson(new SceneGenerationRequestDto { location_id = locationId }),
            (status, response) => {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }
                started = JsonUtility.FromJson<SceneAssetJobDto>(response);
            });
        if (started == null || string.IsNullOrEmpty(started.job_id))
        {
            if (string.IsNullOrEmpty(errorMessage))
            {
                SetError("The service returned an invalid asset-generation job.");
            }
            yield break;
        }
        if (reviewAdventure.asset_generation == null)
        {
            reviewAdventure.asset_generation = new SceneAssetGenerationDto();
        }
        reviewAdventure.asset_generation.status = "running";
        reviewAdventure.asset_generation.job_id = started.job_id;
        pollingSceneAssetJob = true;
        yield return PollSceneAssetGeneration(locationId, started.job_id);
    }

    private IEnumerator PollSceneAssetGeneration(string locationId, string jobId)
    {
        string path = JourneyAnalysisPath() + "/assets/jobs/" + Uri.EscapeDataString(jobId);
        while (true)
        {
            yield return new WaitForSecondsRealtime(MapAnalysisPollIntervalSeconds);
            SceneAssetJobDto result = null;
            bool requestFailed = false;
            yield return SendRequest("GET", path, null, (status, response) => {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    requestFailed = true;
                    return;
                }
                result = JsonUtility.FromJson<SceneAssetJobDto>(response);
            });
            if (requestFailed)
            {
                continue;
            }
            if (result == null || string.IsNullOrEmpty(result.status))
            {
                SetError("The service returned an invalid asset-generation status.");
                continue;
            }
            if (result.status == "running")
            {
                continue;
            }
            if (reviewAdventure.asset_generation == null)
            {
                reviewAdventure.asset_generation = new SceneAssetGenerationDto();
            }
            reviewAdventure.asset_generation.status = result.status;
            reviewAdventure.asset_generation.error = result.error;
            reviewAdventure.asset_generation.proposals = result.proposals ?? new SceneAssetProposalDto[0];
            reviewAdventure.asset_generation.job_id = jobId;
            if (result.status == "failed")
            {
                SetError(string.IsNullOrEmpty(result.error) ? "Asset proposal generation failed." : result.error);
            }
            else if (result.status != "complete")
            {
                SetError("The service returned an invalid asset-generation status.");
            }
            else
            {
                yield return LoadSceneAssetReadiness(locationId);
            }
            pollingSceneAssetJob = false;
            yield break;
        }
    }

    private IEnumerator ReviewSceneAssetProposal(string proposalId, string decision)
    {
        if (string.IsNullOrEmpty(proposalId))
        {
            SetError("The selected asset proposal has no ID.");
            yield break;
        }
        var body = new SceneAssetReviewRequestDto {
            proposal_ids = new[] { proposalId }, decision = decision
        };
        bool reviewed = false;
        yield return SendRequest("POST", JourneyAnalysisPath() + "/assets/review",
            JsonUtility.ToJson(body), (status, response) => {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }
                AdventureRecordResponseDto result = JsonUtility.FromJson<AdventureRecordResponseDto>(response);
                if (result == null || result.adventure == null)
                {
                    SetError("The service returned invalid asset review data.");
                    return;
                }
                UpdateReviewAdventure(result.adventure);
                reviewed = true;
                if (assetPreviewModalOpen && assetTurntablePreview != null && reviewAdventure?.asset_generation?.proposals != null)
                {
                    var pList = reviewAdventure.asset_generation.proposals;
                    if (pList.Length > 0)
                    {
                        currentAssetProposalIndex = Mathf.Clamp(currentAssetProposalIndex, 0, pList.Length - 1);
                        assetTurntablePreview.DisplayMesh(pList[currentAssetProposalIndex].mesh, pList[currentAssetProposalIndex].name);
                    }
                    else
                    {
                        CloseAssetPreviewModal();
                    }
                }
            });
        if (reviewed)
        {
            yield return LoadSceneAssetReadiness(selectedBlueprintLocationId);
        }
    }

    private void DrawSceneDraftWorkflow()
    {
        SceneDraftGenerationDto generation = reviewAdventure.scene_generation;
        if (generation != null)
        {
            GUILayout.Label("Scene generation: " + (generation.status ?? "not started") +
                (string.IsNullOrEmpty(generation.error) ? "" : " - " + generation.error),
                CreationUiStyles.Caption);
            foreach (string warning in generation.warnings ?? new string[0])
            {
                GUILayout.Label("Warning: " + warning, CreationUiStyles.Caption);
            }
            foreach (SceneDraftDto draft in generation.drafts ?? new SceneDraftDto[0])
            {
                if (!pollingRegenerationJob && CreationUiStyles.SecondaryButton("Regenerate"))
                {
                    StartCoroutine(StartRegeneration("scene", draft.draft_id, false));
                }
                if (!string.IsNullOrEmpty(draft.fallback_reason))
                {
                    GUILayout.Label("Fallback draft: " + draft.fallback_reason, CreationUiStyles.Caption);
                }
                if (draft.status == "pending_review")
                {
                    DrawSceneDraft(draft);
                }
                else if (draft.review_status == "accepted")
                {
                    GUILayout.Label("An accepted scene is ready for tactical and immersive play. " +
                        "Existing map reviews and links are preserved.", CreationUiStyles.Status);
                }
            }
            if ((generation.drafts ?? new SceneDraftDto[0]).Length > 0 &&
                !pollingRegenerationJob &&
                CreationUiStyles.SecondaryButton("Regenerate all scene drafts"))
            {
                StartCoroutine(StartRegeneration("scene", "", true));
            }
            if (!string.IsNullOrEmpty(regenerationStatus))
            {
                GUILayout.Label(
                    "Regeneration: " + regenerationStatus +
                    (string.IsNullOrEmpty(regenerationError) ? "" : " - " + regenerationError),
                    CreationUiStyles.Status);
            }
        }
        BlueprintStageDto blueprintStage = reviewAdventure.analysis_stages != null
            ? reviewAdventure.analysis_stages.blueprint : null;
        bool blueprintLayoutReady = blueprintStage != null && blueprintStage.result != null &&
            blueprintStage.result.layout != null && blueprintStage.result.layout.status == "generated";
        if (!blueprintLayoutReady)
        {
            GUILayout.Label("Playable scene generation needs a generated 2D space layout.",
                CreationUiStyles.Caption);
        }
        bool ready = sceneAssetReadiness != null && sceneAssetReadiness.ready && blueprintLayoutReady;
        if (ready && (generation == null || generation.status != "running") &&
            (generation == null || generation.drafts == null ||
             Array.Find(generation.drafts, item => item.status == "pending_review") == null) &&
            (reviewAdventure.generated_scene == null ||
             reviewAdventure.generated_scene.review_status != "accepted") &&
            CreationUiStyles.PrimaryButton("Generate playable 3D map draft"))
        {
            StartCoroutine(StartSceneDraftGeneration(selectedBlueprintLocationId));
        }
    }

    private void DrawSceneDraft(SceneDraftDto draft)
    {
        GUILayout.Label("Scene draft for review (" + draft.geometry_certainty + ")", CreationUiStyles.Section);
        if (draft.grid != null)
        {
            GUILayout.Label(draft.grid.width + " x " + draft.grid.height + " cells; entry " +
                (draft.entry_anchor == null ? "missing" :
                    draft.entry_anchor.x + ", " + draft.entry_anchor.y), CreationUiStyles.Caption);
            DrawSceneDraftGrid(draft);
        }
        foreach (ScenePlacementDto placement in draft.placements ?? new ScenePlacementDto[0])
        {
            GUILayout.Label(placement.component_id + " at " + placement.x + ", " + placement.y +
                " (" + placement.certainty + ")", CreationUiStyles.Caption);
        }
        GUILayout.BeginHorizontal();
        if (CreationUiStyles.PrimaryButton("Accept scene"))
        {
            StartCoroutine(ReviewSceneDraft(draft, true));
        }
        if (CreationUiStyles.SecondaryButton("Reject scene"))
        {
            StartCoroutine(ReviewSceneDraft(draft, false));
        }
        GUILayout.EndHorizontal();
    }

    private void DrawSceneDraftGrid(SceneDraftDto draft)
    {
        MapGridDto grid = draft.grid;
        if (grid == null || grid.cells == null || grid.width < 1 || grid.height < 1)
        {
            return;
        }
        float size = Mathf.Min(24f, 480f / Mathf.Max(grid.width, grid.height));
        Rect rect = GUILayoutUtility.GetRect(grid.width * size, grid.height * size, GUILayout.ExpandWidth(false));
        Color previous = GUI.color;
        foreach (MapCellDto cell in grid.cells)
        {
            GUI.color = cell.kind == "wall" ? new Color(0.28f, 0.26f, 0.24f) :
                cell.kind == "door" ? new Color(0.65f, 0.48f, 0.22f) :
                cell.kind == "floor" ? new Color(0.62f, 0.58f, 0.5f) :
                new Color(0.18f, 0.18f, 0.18f);
            GUI.DrawTexture(new Rect(rect.x + cell.x * size,
                rect.y + (grid.height - 1 - cell.y) * size,
                Mathf.Max(1f, size - 1f), Mathf.Max(1f, size - 1f)), Texture2D.whiteTexture);
        }
        GUI.color = new Color(0.95f, 0.78f, 0.25f);
        foreach (ScenePlacementDto placement in draft.placements ?? new ScenePlacementDto[0])
        {
            GUI.DrawTexture(new Rect(rect.x + placement.x * size + size * 0.3f,
                rect.y + (grid.height - 1 - placement.y) * size + size * 0.3f,
                size * 0.4f, size * 0.4f), Texture2D.whiteTexture);
        }
        GUI.color = previous;
    }

    private IEnumerator StartSceneDraftGeneration(string locationId)
    {
        SceneDraftJobDto started = null;
        yield return SendRequest("POST", JourneyAnalysisPath() + "/scene-drafts/jobs",
            JsonUtility.ToJson(new SceneGenerationRequestDto { location_id = locationId }),
            (status, response) => {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }
                started = JsonUtility.FromJson<SceneDraftJobDto>(response);
            });
        if (started == null || string.IsNullOrEmpty(started.job_id))
        {
            if (string.IsNullOrEmpty(errorMessage))
            {
                SetError("The service returned an invalid scene-generation job.");
            }
            yield break;
        }
        if (reviewAdventure.scene_generation == null)
        {
            reviewAdventure.scene_generation = new SceneDraftGenerationDto();
        }
        reviewAdventure.scene_generation.status = "running";
        reviewAdventure.scene_generation.job_id = started.job_id;
        pollingSceneDraftJob = true;
        yield return PollSceneDraftGeneration(started.job_id);
    }

    private IEnumerator PollSceneDraftGeneration(string jobId)
    {
        string path = JourneyAnalysisPath() + "/scene-drafts/jobs/" + Uri.EscapeDataString(jobId);
        while (true)
        {
            yield return new WaitForSecondsRealtime(MapAnalysisPollIntervalSeconds);
            SceneDraftJobDto result = null;
            bool requestFailed = false;
            yield return SendRequest("GET", path, null, (status, response) => {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    requestFailed = true;
                    return;
                }
                result = JsonUtility.FromJson<SceneDraftJobDto>(response);
            });
            if (requestFailed || result == null || string.IsNullOrEmpty(result.status))
            {
                if (!requestFailed)
                {
                    SetError("The service returned an invalid scene-generation status.");
                }
                continue;
            }
            if (result.status == "running")
            {
                continue;
            }
            if (reviewAdventure.scene_generation == null)
            {
                reviewAdventure.scene_generation = new SceneDraftGenerationDto();
            }
            reviewAdventure.scene_generation.status = result.status;
            reviewAdventure.scene_generation.error = result.error;
            reviewAdventure.scene_generation.drafts = result.drafts ?? new SceneDraftDto[0];
            reviewAdventure.scene_generation.job_id = jobId;
            if (result.status == "failed")
            {
                SetError(string.IsNullOrEmpty(result.error) ? "Scene generation failed." : result.error);
            }
            else if (result.status != "complete")
            {
                SetError("The service returned an invalid scene-generation status.");
            }
            pollingSceneDraftJob = false;
            yield break;
        }
    }

    private IEnumerator ReviewSceneDraft(SceneDraftDto draft, bool accept)
    {
        object body = accept
            ? (object)new SceneDraftReviewRequestDto {
                draft_id = draft.draft_id, decision = "accept", grid = draft.grid,
                entry_anchor = draft.entry_anchor, placements = draft.placements,
            }
            : new SceneDraftRejectRequestDto { draft_id = draft.draft_id, decision = "reject" };
        bool reviewed = false;
        yield return SendRequest("POST", JourneyAnalysisPath() + "/scene-drafts/review",
            JsonUtility.ToJson(body), (status, response) => {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }
                AdventureRecordResponseDto result = JsonUtility.FromJson<AdventureRecordResponseDto>(response);
                if (result == null || result.adventure == null)
                {
                    SetError("The service returned invalid scene-review data.");
                    return;
                }
                UpdateReviewAdventure(result.adventure);
                reviewed = true;
            });
        if (reviewed && accept)
        {
            sceneAssetReadiness = null;
        }
    }

    private string JourneyAnalysisPath()
    {
        return "/api/rulesets/" + Uri.EscapeDataString(selectedRuleset.id) +
            "/adventures/" + Uri.EscapeDataString(reviewAdventure.id) + "/analysis";
    }

    private void UpdateReviewAdventure(AdventureOptionDto adventure)
    {
        reviewAdventure = adventure;
        reviewAdventure.locations = reviewAdventure.locations ?? new AdventureLocationDto[0];
        AddAdventure(adventure);
        if (selectedAdventure != null && selectedAdventure.id == adventure.id)
        {
            selectedAdventure = adventure;
        }
        InitializeSceneLocation(adventure);
    }

    private void InitializeSceneLocation(AdventureOptionDto adventure)
    {
        if (adventure.analysis_stages == null || adventure.analysis_stages.blueprint == null ||
            adventure.analysis_stages.blueprint.result == null)
        {
            return;
        }
        BlueprintLocationDto[] locations =
            adventure.analysis_stages.blueprint.result.locations ?? new BlueprintLocationDto[0];
        bool selectedLocationExists = false;
        foreach (BlueprintLocationDto location in locations)
        {
            if (location.id == selectedBlueprintLocationId)
            {
                selectedLocationExists = true;
                break;
            }
        }
        if (!selectedLocationExists)
        {
            selectedBlueprintLocationId = "";
        }
        if (selectedBlueprintLocationId.Length == 0)
        {
            string workflowLocation = adventure.scene_generation != null &&
                !string.IsNullOrEmpty(adventure.scene_generation.location_id)
                    ? adventure.scene_generation.location_id
                    : adventure.asset_generation != null
                        ? adventure.asset_generation.location_id
                        : "";
            foreach (BlueprintLocationDto location in locations)
            {
                if (!string.IsNullOrEmpty(workflowLocation) && location.id == workflowLocation)
                {
                    selectedBlueprintLocationId = location.id;
                    break;
                }
            }
        }
        if (selectedBlueprintLocationId.Length == 0)
        {
            BlueprintStartingLocationDto[] starts =
                adventure.analysis_stages.blueprint.result.starting_locations ??
                new BlueprintStartingLocationDto[0];
            if (starts.Length == 1 && starts[0].source_supported)
            {
                selectedBlueprintLocationId = starts[0].location_id;
            }
        }
        if (selectedBlueprintLocationId.Length == 0 && locations.Length > 0)
        {
            // Asset proposals are component-level and can be previewed before
            // the optional spatial layout has been reviewed.
            selectedBlueprintLocationId = locations[0].id;
        }
    }

    private IEnumerator RetryJourneyMapAnalysis(string requestBody)
    {
        if (reviewAdventure == null || selectedRuleset == null)
        {
            SetError("Open a journey before retrying map analysis.");
            yield break;
        }
        string path = "/api/rulesets/" + Uri.EscapeDataString(selectedRuleset.id) +
            "/adventures/" + Uri.EscapeDataString(reviewAdventure.id) + "/analyze-maps";
        analyzingJourneyMaps = true;
        string jobId = null;
        yield return SendRequest("POST", path + "/jobs", requestBody, (status, response) => {
            if (!IsSuccess(status))
            {
                SetError(string.IsNullOrEmpty(response) ? "Unable to start map analysis; check the local service connection." : response);
                return;
            }
            MapAnalysisJobDto job = JsonUtility.FromJson<MapAnalysisJobDto>(response);
            if (job == null || string.IsNullOrEmpty(job.job_id))
            {
                SetError("The service returned an invalid map analysis job.");
                return;
            }
            jobId = job.job_id;
        });
        while (!string.IsNullOrEmpty(jobId))
        {
            yield return new WaitForSecondsRealtime(MapAnalysisPollIntervalSeconds);
            MapAnalysisJobDto result = null;
            bool requestFailed = false;
            yield return SendRequest("GET", path + "/jobs/" + Uri.EscapeDataString(jobId), null, (status, response) => {
                if (!IsSuccess(status))
                {
                    SetError(string.IsNullOrEmpty(response) ? "Unable to check map analysis; check the local service connection." : response);
                    requestFailed = true;
                    return;
                }
                result = JsonUtility.FromJson<MapAnalysisJobDto>(response);
            });
            if (requestFailed)
            {
                break;
            }
            if (result == null || string.IsNullOrEmpty(result.status))
            {
                SetError("The service returned an invalid map analysis status.");
                break;
            }
            if (result.status == "running")
            {
                continue;
            }
            if (result.status == "failed")
            {
                SetError(string.IsNullOrEmpty(result.message) ? "Map analysis failed." : result.message);
                break;
            }
            if (result.status != "complete" || result.adventure == null)
            {
                SetError("The service returned an invalid map analysis result.");
                break;
            }
            AddAdventure(result.adventure);
            if (selectedAdventure != null && selectedAdventure.id == result.adventure.id)
            {
                selectedAdventure = result.adventure;
            }
            var oldLocations = reviewAdventure.locations;
            var newLocations = result.adventure.locations ?? new AdventureLocationDto[0];
            bool wasFallback = reviewLocationIndex == oldLocations.Length;
            for (int i = 0; i < newLocations.Length; i++)
            {
                foreach (AdventureLocationDto oldLocation in oldLocations)
                {
                    if (oldLocation.id == newLocations[i].id)
                    {
                        newLocations[i] = oldLocation;
                        break;
                    }
                }
            }
            reviewAdventure.locations = newLocations;
            reviewAdventure.map_analysis = result.adventure.map_analysis;
            reviewAdventure.analysis_stages = result.adventure.analysis_stages;
            reviewAdventure.asset_generation = result.adventure.asset_generation;
            reviewAdventure.scene_generation = result.adventure.scene_generation;
            reviewAdventure.generated_scene = result.adventure.generated_scene;
            InitializeSceneLocation(reviewAdventure);
            if (wasFallback)
            {
                reviewLocationIndex = newLocations.Length;
            }
            break;
        }
        analyzingJourneyMaps = false;
    }

    private void DrawReviewSaveControls()
    {
        if (CreationUiStyles.PrimaryButton("Save map review"))
        {
            StartCoroutine(SaveMapReview());
        }
        if (CreationUiStyles.TertiaryButton("Discard changes and return"))
        {
            StartCoroutine(LoadAdventures());
        }
    }

    private void DrawNarrativeReview()
    {
        GUILayout.Label("Adventure-wide narrative fallback", CreationUiStyles.Section);
        GUILayout.Label("This board may contain multiple areas. Select a walkable entry tile.", CreationUiStyles.Caption);
        NarrativeTileDto[] tiles = reviewFallback.tiles ?? new NarrativeTileDto[0];
        if (tiles.Length == 0)
        {
            GUILayout.Label("Narrative synthesis produced no tiles; a fallback entry cannot be selected.", CreationUiStyles.Body);
        }
        else
        {
            int maxX = 0, maxY = 0;
            foreach (NarrativeTileDto tile in tiles)
            {
                maxX = Mathf.Max(maxX, tile.x);
                maxY = Mathf.Max(maxY, tile.y);
            }
            float scale = Mathf.Min(20f, 600f / Mathf.Max(1, maxX + 1));
            Rect rect = GUILayoutUtility.GetRect((maxX + 1) * scale, (maxY + 1) * scale, GUILayout.ExpandWidth(false));
            Color previous = GUI.color;
            foreach (NarrativeTileDto tile in tiles)
            {
                GUI.color = tile.walkable ? new Color(0.3f, 0.8f, 0.3f) : new Color(0.35f, 0.35f, 0.35f);
                GUI.DrawTexture(new Rect(rect.x + tile.x * scale, rect.y + tile.y * scale,
                    Mathf.Max(1f, scale - 1f), Mathf.Max(1f, scale - 1f)), Texture2D.whiteTexture);
            }
            GUI.color = previous;
            Event current = Event.current;
            if (current.type == EventType.MouseDown && current.button == 0 && rect.Contains(current.mousePosition))
            {
                int x = Mathf.FloorToInt((current.mousePosition.x - rect.x) / scale);
                int y = Mathf.FloorToInt((current.mousePosition.y - rect.y) / scale);
                foreach (NarrativeTileDto tile in tiles)
                {
                    if (tile.x == x && tile.y == y && tile.walkable)
                    {
                        reviewFallback.entry_anchor = new MapPointDto { x = x, y = y };
                        current.Use();
                        break;
                    }
                }
            }
        }
        GUILayout.Label("Entry tile: " + (reviewFallback.entry_anchor == null ? "not set" :
            reviewFallback.entry_anchor.x + ", " + reviewFallback.entry_anchor.y), CreationUiStyles.Caption);
        if (CreationUiStyles.SecondaryButton("Use narrative fallback as starting location"))
        {
            reviewAdventure.starting_location = "narrative";
        }
        DrawLinks("narrative", reviewFallback.links ?? new MapLinkDto[0],
            links => reviewFallback.links = links);
    }

    private void ReplaceReviewGrid(AdventureLocationDto location)
    {
        int[] values = new int[6];
        for (int i = 0; i < values.Length; i++)
        {
            if (!int.TryParse(reviewGridFields[i], out values[i]))
            {
                SetError("Grid dimensions and bounds must be integers.");
                return;
            }
        }
        int width = values[0], height = values[1];
        if (width < 1 || height < 1 || width > 128 || height > 128 || width * height > 4096 ||
            values[2] < 0 || values[3] < 0 || values[4] > location.source.width ||
            values[5] > location.source.height || values[2] >= values[4] || values[3] >= values[5])
        {
            SetError("Grid dimensions or bounds are outside the supported image limits.");
            return;
        }
        MapGridDto oldGrid = location.grid;
        var previousCells = new Dictionary<string, MapCellDto>();
        if (oldGrid != null && oldGrid.cells != null)
        {
            foreach (MapCellDto cell in oldGrid.cells)
            {
                if (cell != null) previousCells[cell.x + "," + cell.y] = cell;
            }
        }
        var cells = new MapCellDto[width * height];
        for (int y = 0; y < height; y++)
        {
            for (int x = 0; x < width; x++)
            {
                previousCells.TryGetValue(x + "," + y, out MapCellDto existing);
                cells[y * width + x] = existing ?? new MapCellDto { x = x, y = y, kind = "void", confidence = 1f };
            }
        }
        location.grid = new MapGridDto {
            width = width, height = height, bounds = new[] { values[2], values[3], values[4], values[5] },
            cells = cells, confidence = 1f, status = "pending_review"
        };
        location.status = "pending_review";
    }

    private void DrawMapPreview(AdventureLocationDto location)
    {
        if (reviewMapImage == null || reviewMapImageId != location.id)
        {
            GUILayout.Label("Loading map image...", CreationUiStyles.Status);
            return;
        }
        float width = Mathf.Min(600f, Mathf.Max(150f, Screen.width - 100f));
        float height = width * location.source.height / location.source.width;
        Rect rect = GUILayoutUtility.GetRect(width, height, GUILayout.ExpandWidth(false));
        GUI.DrawTexture(rect, reviewMapImage, ScaleMode.StretchToFill);
        MapGridDto grid = location.grid;
        if (grid == null || grid.cells == null || grid.bounds == null || grid.bounds.Length != 4 ||
            grid.width < 1 || grid.height < 1)
        {
            return;
        }
        float left = rect.x + rect.width * grid.bounds[0] / location.source.width;
        float top = rect.y + rect.height * grid.bounds[1] / location.source.height;
        float cellWidth = rect.width * (grid.bounds[2] - grid.bounds[0]) / location.source.width / grid.width;
        float cellHeight = rect.height * (grid.bounds[3] - grid.bounds[1]) / location.source.height / grid.height;
        Color previous = GUI.color;
        foreach (MapCellDto cell in grid.cells)
        {
            if (cell == null) continue;
            GUI.color = cell.kind == "wall" ? new Color(1f, 0f, 0f, 0.35f) :
                cell.kind == "floor" ? new Color(0f, 1f, 0f, 0.2f) :
                cell.kind == "door" ? new Color(1f, 0.8f, 0f, 0.4f) :
                cell.kind == "water" ? new Color(0f, 0.5f, 1f, 0.4f) :
                cell.kind == "obstacle" ? new Color(1f, 0.4f, 0f, 0.4f) :
                new Color(0f, 0f, 0f, 0.25f);
            GUI.DrawTexture(new Rect(left + cell.x * cellWidth, top + cell.y * cellHeight,
                Mathf.Max(1f, cellWidth - 1f), Mathf.Max(1f, cellHeight - 1f)), Texture2D.whiteTexture);
        }
        GUI.color = previous;
        Event current = Event.current;
        if (current.type != EventType.MouseDown || current.button != 0 || cellWidth <= 0f || cellHeight <= 0f)
        {
            return;
        }
        int selectedX = Mathf.FloorToInt((current.mousePosition.x - left) / cellWidth);
        int selectedY = Mathf.FloorToInt((current.mousePosition.y - top) / cellHeight);
        foreach (MapCellDto cell in grid.cells)
        {
            if (cell != null && cell.x == selectedX && cell.y == selectedY)
            {
                if (reviewPaintKind == "entry")
                {
                    if (cell.kind != "floor" && cell.kind != "door")
                    {
                        SetError("Choose a floor or door tile for the entry.");
                    }
                    else
                    {
                        location.entry_anchor = new MapPointDto { x = selectedX, y = selectedY };
                    }
                }
                else
                {
                    cell.kind = reviewPaintKind;
                    cell.confidence = 1f;
                    location.status = "pending_review";
                }
                current.Use();
                break;
            }
        }
    }

    private void DrawMapLinks(AdventureLocationDto location)
    {
        DrawLinks(location.id, location.links ?? new MapLinkDto[0], links => location.links = links);
    }

    private void DrawLinks(string sourceId, MapLinkDto[] links, Action<MapLinkDto[]> setLinks)
    {
        GUILayout.Label("Transitions", CreationUiStyles.Section);
        for (int i = 0; i < links.Length; i++)
        {
            MapLinkDto link = links[i];
            GUILayout.BeginHorizontal();
            GUILayout.Label(link.source.x + "," + link.source.y + " -> " +
                link.destination_location + " (" + link.destination_entry.x + "," + link.destination_entry.y + ")");
            if (GUILayout.Button("Remove", GUILayout.Width(70f)))
            {
                var remaining = new List<MapLinkDto>(links);
                remaining.RemoveAt(i);
                setLinks(remaining.ToArray());
            }
            GUILayout.EndHorizontal();
        }
        bool narrativeDestination = reviewDestinationIndex == reviewAdventure.locations.Length;
        string destinationId = narrativeDestination ? "narrative" : reviewAdventure.locations[reviewDestinationIndex].id;
        string destinationName = narrativeDestination ? "Narrative fallback" : reviewAdventure.locations[reviewDestinationIndex].name;
        if (CreationUiStyles.SecondaryButton("Destination: " + destinationName))
        {
            reviewDestinationIndex = (reviewDestinationIndex + 1) % (reviewAdventure.locations.Length + 1);
        }
        GUILayout.Label("Source x, y and destination x, y", CreationUiStyles.Caption);
        GUILayout.BeginHorizontal();
        reviewLinkSourceX = GUILayout.TextField(reviewLinkSourceX, GUILayout.Width(60f));
        reviewLinkSourceY = GUILayout.TextField(reviewLinkSourceY, GUILayout.Width(60f));
        reviewLinkEntryX = GUILayout.TextField(reviewLinkEntryX, GUILayout.Width(60f));
        reviewLinkEntryY = GUILayout.TextField(reviewLinkEntryY, GUILayout.Width(60f));
        GUILayout.EndHorizontal();
        if (CreationUiStyles.SecondaryButton("Add transition"))
        {
            if (!int.TryParse(reviewLinkSourceX, out int sx) || !int.TryParse(reviewLinkSourceY, out int sy) ||
                !int.TryParse(reviewLinkEntryX, out int dx) || !int.TryParse(reviewLinkEntryY, out int dy))
            {
                SetError("Transition coordinates must be integers.");
            }
            else
            {
                var updated = new List<MapLinkDto>(links);
                updated.Add(new MapLinkDto {
                    source = new MapPointDto { x = sx, y = sy },
                    destination_location = destinationId,
                    destination_entry = new MapPointDto { x = dx, y = dy }
                });
                setLinks(updated.ToArray());
            }
        }
    }

    private IEnumerator SaveMapReview()
    {
        var updates = new List<MapLocationReviewDto>();
        foreach (AdventureLocationDto location in reviewAdventure.locations)
        {
            updates.Add(new MapLocationReviewDto {
                id = location.id, status = location.status,
                has_grid = location.grid != null, grid = location.grid,
                has_entry = location.entry_anchor != null, entry_anchor = location.entry_anchor,
                links = location.links ?? new MapLinkDto[0]
            });
        }
        var body = new AdventureReviewRequestDto {
            locations = updates.ToArray(), starting_location = reviewAdventure.starting_location ?? "",
            fallback = new NarrativeFallbackReviewDto {
                has_entry = reviewFallback.entry_anchor != null, entry_anchor = reviewFallback.entry_anchor,
                links = reviewFallback.links ?? new MapLinkDto[0]
            }
        };
        string path = "/api/rulesets/" + Uri.EscapeDataString(selectedRuleset.id) +
            "/adventures/" + Uri.EscapeDataString(reviewAdventure.id) + "/review";
        yield return SendRequest("PUT", path, JsonUtility.ToJson(body), (status, response) => {
            if (!IsSuccess(status))
            {
                SetError(response);
                return;
            }
            AdventureIngestResponseDto result = JsonUtility.FromJson<AdventureIngestResponseDto>(response);
            if (result == null || result.adventure == null)
            {
                SetError("The service returned an invalid adventure.");
                return;
            }
            AddAdventure(result.adventure);
            if (selectedAdventure != null && selectedAdventure.id == result.adventure.id)
            {
                selectedAdventure = result.adventure;
            }
            screen = ClientScreen.Journeys;
        });
    }

    private IEnumerator CreateDraft(string templateId)
    {
        var request = new CreateDraftRequestDto
        {
            ruleset_id = selectedRuleset.id,
            name = characterName,
            policy = "guided",
            template_id = templateId
        };
        yield return SendRequest(
            "POST",
            "/api/drafts",
            JsonUtility.ToJson(request),
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }

                ApplyDraft(JsonUtility.FromJson<DraftResponseDto>(response));
                screen = ClientScreen.Editing;
            });
    }

    private IEnumerator LoadDraftList()
    {
        if (selectedRuleset == null)
        {
            SetError("Choose a game before resuming a saved draft.");
            yield break;
        }
        string selectedRulesetId = selectedRuleset.id;

        yield return SendRequest(
            "GET",
            "/api/drafts",
            null,
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }

                var drafts = JsonUtility.FromJson<DraftListDto>(response)?.drafts
                    ?? new DraftRecordDto[0];
                var matchingDrafts = new List<DraftRecordDto>();
                foreach (var saved in drafts)
                {
                    if (saved != null && saved.ruleset_id == selectedRulesetId)
                    {
                        matchingDrafts.Add(saved);
                    }
                }
                savedDrafts = matchingDrafts.ToArray();
                screen = ClientScreen.Drafts;
            });
    }

    private void DrawDraftList()
    {
        GUILayout.Label("Saved drafts", CreationUiStyles.Title);
        if (savedDrafts.Length == 0)
        {
            GUILayout.Label(
                "No saved drafts for " + selectedRuleset.name + ".",
                CreationUiStyles.Body);
        }
        foreach (var saved in savedDrafts)
        {
            GUILayout.BeginHorizontal();
            if (CreationUiStyles.SecondaryButton(
                saved.name + " - " + saved.ruleset_id,
                GUILayout.ExpandWidth(true)))
            {
                StartCoroutine(ResumeDraft(saved.id, saved.ruleset_id));
            }
            if (DeleteItemButton("Delete draft"))
            {
                pendingDeleteId = saved.id;
                pendingDeleteName = string.IsNullOrEmpty(saved.name) ? "this draft" : saved.name;
                pendingDeleteIsJourney = false;
            }
            GUILayout.EndHorizontal();
        }
        if (CreationUiStyles.TertiaryButton("Back to creation options"))
        {
            screen = ClientScreen.Templates;
        }
    }

    private IEnumerator ResumeDraft(string id, string rulesetId)
    {
        var matchingRuleset = FindRuleset(rulesetId);
        if (matchingRuleset == null)
        {
            SetError("The ruleset used by this draft is not installed.");
            yield break;
        }
        selectedRuleset = matchingRuleset;
        activeTheme = matchingRuleset.theme;
        var loaded = false;
        yield return SendRequest(
            "GET",
            "/api/drafts/" + Uri.EscapeDataString(id),
            null,
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }
                ApplyDraft(JsonUtility.FromJson<DraftResponseDto>(response));
                loaded = true;
            });
        if (!loaded)
        {
            yield break;
        }
        yield return LoadFlow(rulesetId);
        screen = ClientScreen.Editing;
    }

    private IEnumerator DeleteDraft(string id)
    {
        yield return SendRequest(
            "DELETE",
            "/api/drafts/" + Uri.EscapeDataString(id),
            null,
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }

                var remainingDrafts = new List<DraftRecordDto>();
                foreach (var saved in savedDrafts)
                {
                    if (saved != null && saved.id != id)
                    {
                        remainingDrafts.Add(saved);
                    }
                }
                savedDrafts = remainingDrafts.ToArray();
            });
    }

    private RulesetOptionDto FindRuleset(string id)
    {
        foreach (var item in rulesets)
        {
            if (item.id == id)
            {
                return item;
            }
        }
        return null;
    }

    // JsonUtility materializes JSON null object fields as empty DTO instances.
    private static GeneratedPortraitDto NormalizeCandidate(
        GeneratedPortraitDto candidate)
    {
        return candidate != null && !string.IsNullOrEmpty(candidate.candidate_id)
            ? candidate
            : null;
    }

    private static GeneratedPortraitDto NormalizeAppliedPortrait(
        GeneratedPortraitDto applied)
    {
        return applied != null && !string.IsNullOrEmpty(applied.portrait_id)
            ? applied
            : null;
    }

    private void ApplyDraft(DraftResponseDto response, bool preserveLocalValues = false)
    {
        draft = response;
        draftId = response.draft.id;
        characterName = response.draft.name;
        activeTheme = response.theme;
        var recipe = response.model_recipe ?? response.draft?.model_recipe;
        LoadAppearanceColors(recipe);
        if (recipe != null && turntablePreview != null)
        {
            turntablePreview.UpdateRecipe(recipe);
        }
        serverFieldValues.Clear();
        if (!preserveLocalValues)
        {
            textValues.Clear();
            selectedValues.Clear();
            skillRankValues.Clear();
            scrollPosition = Vector2.zero;
            portraitPickerOpen = false;
        }
        foreach (var fieldValue in response.field_values ?? new DraftFieldValueDto[0])
        {
            serverFieldValues[fieldValue.field_id] = fieldValue;
            if (preserveLocalValues)
            {
                if (!selectedValues.ContainsKey(fieldValue.field_id) &&
                    fieldValue.selected_values != null &&
                    fieldValue.selected_values.Length > 0)
                {
                    selectedValues[fieldValue.field_id] =
                        new HashSet<string>(fieldValue.selected_values);
                }
                continue;
            }
            if (fieldValue.is_number)
            {
                textValues[fieldValue.field_id] =
                    fieldValue.number_value.ToString(
                        System.Globalization.CultureInfo.InvariantCulture);
            }
            else if (!string.IsNullOrEmpty(fieldValue.text_value))
            {
                textValues[fieldValue.field_id] = fieldValue.text_value;
            }
            selectedValues[fieldValue.field_id] =
                new HashSet<string>(fieldValue.selected_values ?? new string[0]);
            if (fieldValue.skill_allocation != null)
            {
                foreach (var option in fieldValue.skill_allocation.options
                    ?? new SkillAllocationOptionDto[0])
                {
                    skillRankValues[option.skill_id] = option.ranks;
                }
            }

        }

        var generation = response.portrait_generation;
        var candidate = generation != null
            ? NormalizeCandidate(generation.candidate)
            : null;
        var applied = generation != null
            ? NormalizeAppliedPortrait(generation.applied)
            : null;
        if (!preserveLocalValues)
        {
            portraitGenerationDescription = candidate != null &&
                candidate.provenance != null
                ? candidate.provenance.description ?? ""
                : applied != null && applied.provenance != null
                    ? applied.provenance.description ?? ""
                    : "";
        }
        if (candidate == null)
        {
            candidatePortraitId = "";
            if (candidatePortraitTexture != null)
            {
                Destroy(candidatePortraitTexture);
                candidatePortraitTexture = null;
            }
        }
        else if (!string.IsNullOrEmpty(candidate.image_url))
        {
            if (candidatePortraitId != candidate.candidate_id)
            {
                candidatePortraitId = candidate.candidate_id;
                if (candidatePortraitTexture != null)
                {
                    Destroy(candidatePortraitTexture);
                    candidatePortraitTexture = null;
                }
            }
            if (candidatePortraitTexture == null)
            {
                StartCoroutine(LoadGeneratedPortraitImage(
                    candidate.image_url,
                    candidate.candidate_id,
                    GeneratedPortraitImageTarget.Candidate));
            }
        }
        if (applied == null)
        {
            appliedGeneratedPortraitReference = "";
            if (appliedGeneratedPortraitTexture != null)
            {
                Destroy(appliedGeneratedPortraitTexture);
                appliedGeneratedPortraitTexture = null;
            }
        }
        else if (!string.IsNullOrEmpty(applied.image_url))
        {
            if (appliedGeneratedPortraitReference != applied.reference)
            {
                appliedGeneratedPortraitReference = applied.reference;
                if (appliedGeneratedPortraitTexture != null)
                {
                    Destroy(appliedGeneratedPortraitTexture);
                    appliedGeneratedPortraitTexture = null;
                }
            }
            if (appliedGeneratedPortraitTexture == null)
            {
                StartCoroutine(LoadGeneratedPortraitImage(
                    applied.image_url,
                    applied.reference,
                    GeneratedPortraitImageTarget.Applied));
            }
        }
    }

    private void LoadAppearanceColors(ModelRecipeDto recipe)
    {
        appearanceColors.Clear();
        if (recipe == null)
        {
            return;
        }

        foreach (string tintName in new[] { "skin", "hair", "cloths", "secondary", "pants", "iris" })
        {
            string value = recipe.GetPaletteTint(tintName);
            if (ColorUtility.TryParseHtmlString(value, out var color))
            {
                appearanceColors[tintName] =
                    "#" + ColorUtility.ToHtmlStringRGB(color);
            }
        }
    }

    private void DrawCreationStep()
    {
        int stepIndex = FindStepIndex(draft.current_step);
        if (stepIndex < 0 || stepIndex >= flow.creation_flow.steps.Length)
        {
            GUILayout.Label(
                "The saved draft references an unavailable creation step.",
                CreationUiStyles.Body);
            if (CreationUiStyles.TertiaryButton("Back to rulesets"))
            {
                screen = ClientScreen.Rulesets;
            }
            return;
        }

        var step = flow.creation_flow.steps[stepIndex];
        if (bodyScrollStepId != step.id)
        {
            bodyScrollStepId = step.id;
            bodyScrollPosition = Vector2.zero;
        }

        if (stepSummaryHeader == null)
        {
            stepSummaryHeader = GetComponent<StepSummaryHeader>() ?? gameObject.AddComponent<StepSummaryHeader>();
        }

        Color accentColor = new Color(0.84f, 0.68f, 0.40f);
        Color textColor = Color.white;
        if (activeTheme != null && activeTheme.tokens != null)
        {
            if (ColorUtility.TryParseHtmlString(activeTheme.tokens.accent, out var parsedAccent))
            {
                accentColor = parsedAccent;
            }
            if (ColorUtility.TryParseHtmlString(activeTheme.tokens.text, out var parsedText))
            {
                textColor = parsedText;
            }
        }

        var progressItems = BuildStepProgress(stepIndex);
        stepSummaryHeader.UpdateProgress(progressItems, accentColor, textColor);
        int requestedFromSummary = stepSummaryHeader.DrawHeader();
        if (requestedFromSummary >= 0 && requestedFromSummary != stepIndex)
        {
            StartCoroutine(SaveStepAndNavigate(stepIndex, requestedFromSummary));
            return;
        }

        GUILayout.Label(step.label, CreationUiStyles.Title);
        GUILayout.BeginVertical(GUI.skin.box);
        string primaryAction = stepIndex + 1 < flow.creation_flow.steps.Length
            ? "Save and continue"
            : "Review character";
        bool previousEnabled = GUI.enabled;
        GUI.enabled = previousEnabled && !requestInProgress;
        if (CreationUiStyles.PrimaryButton(
            CreationIcons.ActionContent(CreationIcons.Continue, primaryAction)))
        {
            StartCoroutine(SaveStepAndContinue(stepIndex));
        }
        GUI.enabled = previousEnabled && !requestInProgress;
        if (CreationUiStyles.TertiaryButton(
            CreationIcons.ActionContent(CreationIcons.Save, "Save draft and exit"),
            GUILayout.ExpandWidth(true)))
        {
            StartCoroutine(SaveStepAndExit(stepIndex));
        }
        GUI.enabled = previousEnabled;
        DrawScoreGroups(step);
        GUILayout.EndVertical();
        CreationUiStyles.DrawDivider();

        if (Event.current.type == EventType.Repaint)
        {
            Rect chromeRect = GUILayoutUtility.GetLastRect();
            if (chromeRect.height > 0f)
            {
                editingChromeBottom = chromeRect.yMax;
            }
        }
        float bodyHeight = Mathf.Max(
            120f,
            editingChromeBottom > 0f
                ? editingAreaHeight - editingChromeBottom - 12f
                : editingAreaHeight * 0.35f);
        bodyScrollPosition = GUILayout.BeginScrollView(
            bodyScrollPosition,
            false,
            false,
            GUILayout.Height(bodyHeight));
        foreach (var field in step.fields)
        {
            DrawField(field);
        }
        GUILayout.EndScrollView();
    }

    private void DrawScoreGroups(CreationStepDto step)
    {
        foreach (var group in flow.creation_flow.score_groups
            ?? new CreationScoreGroupDto[0])
        {
            if (!GroupIsOnStep(group, step))
            {
                continue;
            }

            bool hasRolled = GroupRollCount(group.id) > 0;
            if (hasRolled && !group.allow_reroll)
            {
                continue;
            }
            GUILayout.Space(8);
            string label = hasRolled
                ? "Reroll All Ability Scores"
                : "Roll All Ability Scores";
            if (CreationUiStyles.TertiaryButton(
                CreationIcons.ActionContent(CreationIcons.Ability, label)))
            {
                StartCoroutine(RollGroup(group.id));
            }
        }
    }

    private static bool GroupIsOnStep(
        CreationScoreGroupDto group,
        CreationStepDto step)
    {
        if (group.field_ids == null || group.field_ids.Length == 0)
        {
            return false;
        }
        foreach (var fieldId in group.field_ids)
        {
            bool found = false;
            foreach (var field in step.fields)
            {
                if (field.id == fieldId)
                {
                    found = true;
                    break;
                }
            }
            if (!found)
            {
                return false;
            }
        }
        return true;
    }

    private int GroupRollCount(string groupId)
    {
        int count = 0;
        foreach (var rollEvent in draft.draft.ability_roll_events
            ?? new AbilityRollEventDto[0])
        {
            if (rollEvent.scope == "group" && rollEvent.group_id == groupId)
            {
                count++;
            }
        }
        return count;
    }

    private int FindStepIndex(string stepId)
    {
        if (flow == null || flow.creation_flow == null)
        {
            return -1;
        }
        for (int index = 0; index < flow.creation_flow.steps.Length; index++)
        {
            if (flow.creation_flow.steps[index].id == stepId)
            {
                return index;
            }
        }
        return -1;
    }

    private List<StepSummaryHeader.StepSummaryItem> BuildStepProgress(int currentStepIndex)
    {
        var items = new List<StepSummaryHeader.StepSummaryItem>();
        if (flow == null || flow.creation_flow == null || flow.creation_flow.steps == null)
        {
            return items;
        }

        for (int i = 0; i < flow.creation_flow.steps.Length; i++)
        {
            var step = flow.creation_flow.steps[i];
            bool isCurrent = i == currentStepIndex;
            bool isPast = i < currentStepIndex;
            string summary = GetStepSummaryText(step);
            bool hasSelection = !string.IsNullOrEmpty(summary);

            items.Add(new StepSummaryHeader.StepSummaryItem
            {
                Index = i,
                Title = step.label,
                Summary = summary,
                IsCurrent = isCurrent,
                IsPast = isPast,
                HasSelection = hasSelection
            });
        }
        return items;
    }

    private string GetStepSummaryText(CreationStepDto step)
    {
        if (step.fields == null || step.fields.Length == 0)
        {
            return "";
        }

        // 1. Check number fields (Ability Scores / Characteristics)
        var numParts = new List<string>();
        foreach (var field in step.fields)
        {
            if (field.type == "number")
            {
                string val = textValues.ContainsKey(field.id) ? textValues[field.id] : "";
                if (string.IsNullOrEmpty(val) && serverFieldValues.TryGetValue(field.id, out var sv) && sv.is_number)
                {
                    val = sv.number_value.ToString(System.Globalization.CultureInfo.InvariantCulture);
                }
                if (!string.IsNullOrEmpty(val) && val != "0")
                {
                    string abbr = field.label.Length > 3 ? field.label.Substring(0, 3).ToUpper() : field.label.ToUpper();
                    numParts.Add(abbr + " " + val);
                }
            }
        }
        if (numParts.Count > 0)
        {
            return string.Join(" · ", numParts.ToArray());
        }

        // 2. Check skill allocation
        foreach (var field in step.fields)
        {
            if (field.skill_selection == "ranks")
            {
                int count = 0;
                float totalRanks = 0;
                foreach (var kvp in skillRankValues)
                {
                    if (kvp.Value > 0)
                    {
                        count++;
                        totalRanks += kvp.Value;
                    }
                }
                if (count > 0)
                {
                    return count + " skills (" + totalRanks + " ranks)";
                }
            }
            else if (field.skill_selection == "trained")
            {
                var selected = GetSelectedValues(field.id);
                if (selected.Count > 0)
                {
                    return selected.Count + " trained skills";
                }
            }
        }

        // 3. Check equipment
        foreach (var field in step.fields)
        {
            if (field.definition_type == "item" || field.category == "equipment")
            {
                if (draft != null && draft.equipment_shop != null && draft.equipment_shop.state != null)
                {
                    var state = draft.equipment_shop.state;
                    int itemCount = state.items != null ? state.items.Length : 0;
                    string wealth = state.remaining_wealth != null
                        ? FormatCurrency(state.remaining_wealth, draft.equipment_shop.currency)
                        : "";
                    if (itemCount > 0 && !string.IsNullOrEmpty(wealth))
                    {
                        return itemCount + " items · " + wealth;
                    }
                    if (itemCount > 0) return itemCount + " items";
                    if (!string.IsNullOrEmpty(wealth)) return wealth;
                }
                var selected = GetSelectedValues(field.id);
                if (selected.Count > 0)
                {
                    return selected.Count + " items selected";
                }
            }
        }

        // 4. Check multiple-choice fields (feats, talents)
        foreach (var field in step.fields)
        {
            if (field.type == "choice" && field.multiple)
            {
                var selected = GetSelectedValues(field.id);
                if (selected.Count > 0)
                {
                    var labels = new List<string>();
                    foreach (var optId in selected)
                    {
                        labels.Add(FindOptionLabel(field, optId));
                    }
                    if (labels.Count <= 2)
                    {
                        return string.Join(", ", labels.ToArray());
                    }
                    return labels[0] + " (+" + (labels.Count - 1) + " more)";
                }
            }
        }

        // 5. Check single-choice fields (race, class, homeworld, career)
        foreach (var field in step.fields)
        {
            if (field.type == "choice" && !field.multiple)
            {
                var selected = GetSelectedValues(field.id);
                if (selected.Count == 0 && serverFieldValues.TryGetValue(field.id, out var sv) && sv.selected_values != null && sv.selected_values.Length > 0)
                {
                    selected = new HashSet<string>(sv.selected_values);
                }
                if (selected.Count > 0)
                {
                    foreach (var optId in selected)
                    {
                        return FindOptionLabel(field, optId);
                    }
                }
            }
        }

        // 6. Check presentation fields (portrait, token, model, name)
        foreach (var field in step.fields)
        {
            if (field.type == "presentation")
            {
                string val = textValues.ContainsKey(field.id) ? textValues[field.id] : "";
                if (!string.IsNullOrEmpty(val))
                {
                    return field.label + " configured";
                }
            }
            if (field.type == "text" && field.id == "name")
            {
                string val = textValues.ContainsKey(field.id) ? textValues[field.id] : characterName;
                if (!string.IsNullOrEmpty(val))
                {
                    return val;
                }
            }
        }

        return "";
    }

    private static string FindOptionLabel(CreationFieldDto field, string optionId)
    {
        if (field.options != null)
        {
            foreach (var opt in field.options)
            {
                if (opt.id == optionId)
                {
                    return opt.label;
                }
            }
        }
        return optionId;
    }

    private void DrawField(CreationFieldDto field)
    {
        GUILayout.Space(6);
        bool fieldRequired = IsFieldRequired(field);
        GUILayout.Label(field.label + (fieldRequired ? " *" : ""), CreationUiStyles.FieldLabel);
        if (field.type == "presentation" && field.slot == "gender_presentation")
        {
            DrawGenderPresentationField(field);
            return;
        }
        if (field.type == "presentation" && field.slot == "portrait")
        {
            DrawPortraitField(field);
            return;
        }
        if (field.type == "number" ||
            (field.type == "presentation" && field.slot == "scale"))
        {
            bool individuallyRollable =
                field.type == "number" && IsIndividuallyRollable(field);
            string value = textValues.ContainsKey(field.id) ? textValues[field.id] : "";
            if (individuallyRollable)
            {
                GUILayout.BeginHorizontal();
                textValues[field.id] = GUILayout.TextField(
                    value,
                    CreationUiStyles.Input,
                    GUILayout.ExpandWidth(true));
                var rollValue = serverFieldValues.ContainsKey(field.id)
                    ? serverFieldValues[field.id]
                    : null;
                bool hasRolled = rollValue != null && rollValue.roll_count > 0;
                string buttonLabel = hasRolled
                    ? "Reroll " + field.label
                    : "Roll " + field.label;
                if (!hasRolled || field.roll.allow_reroll)
                {
                    if (CreationUiStyles.IconButton(
                        CreationIcons.IconContent(CreationIcons.Dice, buttonLabel)))
                    {
                        StartCoroutine(RollField(field.id));
                    }
                }
                GUILayout.EndHorizontal();
            }
            else
            {
                textValues[field.id] = GUILayout.TextField(value, CreationUiStyles.Input);
            }
            GUILayout.Label(
                "Allowed range: " + field.minimum + " - " + field.maximum,
                CreationUiStyles.Caption);
            if (individuallyRollable)
            {
                GUILayout.Label(
                    "Roll " + field.roll.dice_count + "d" + field.roll.die_sides +
                    (field.roll.drop_lowest > 0
                        ? ", drop lowest " + field.roll.drop_lowest
                        : ""),
                    CreationUiStyles.Caption);
                var rollValue = serverFieldValues.ContainsKey(field.id)
                    ? serverFieldValues[field.id]
                    : null;
                bool hasRolled = rollValue != null && rollValue.roll_count > 0;
                if (hasRolled)
                {
                    GUILayout.Label(
                        "Last roll: " + JoinValues(rollValue.roll_dice) +
                        FormatDroppedDice(rollValue.roll_dropped) +
                        " = " + rollValue.roll_score,
                        CreationUiStyles.Caption);
                }
            }
        }
        else if (field.type == "text" || field.type == "presentation")
        {
            string value = textValues.ContainsKey(field.id) ? textValues[field.id] : "";
            textValues[field.id] = GUILayout.TextField(value, CreationUiStyles.Input);
        }
        else if (field.type == "choice")
        {
            if (field.skill_selection == "ranks")
            {
                DrawSkillRanks(field);
                return;
            }
            if (field.skill_selection == "trained")
            {
                DrawTrainedSkills(field);
                return;
            }
            if (field.definition_type == "feat")
            {
                DrawFeatChoices(field);
                return;
            }
            if ((field.definition_type == "item" || field.category == "equipment") &&
                draft != null && draft.equipment_shop != null)
            {
                DrawEquipmentShop(field);
                return;
            }
            if (HasNestedOptions(field))
            {
                DrawNestedChoices(field);
                return;
            }
            var selected = GetSelectedValues(field.id);
            foreach (var option in field.options ?? new CreationOptionDto[0])
            {
                bool isSelected = selected.Contains(option.id);
                string displayLabel = option.label + (isSelected ? "  [Selected]" : "");
                bool next = GUILayout.Toggle(
                    isSelected,
                    displayLabel,
                    CreationUiStyles.Selection);
                if (next)
                {
                    if (!field.multiple)
                    {
                        selected.Clear();
                    }
                    selected.Add(option.id);
                }
                else if (field.multiple)
                {
                    selected.Remove(option.id);
                }
                else if (isSelected && !field.required)
                {
                    selected.Clear();
                }
            }
        }
        else
        {
            GUILayout.Label("Unsupported field: " + field.type);
        }
    }

    private bool IsFieldRequired(CreationFieldDto field)
    {
        if (!field.required)
        {
            return false;
        }
        return field.type != "presentation" ||
            field.slot != "gender_presentation" ||
            draft == null ||
            draft.requires_gender_presentation;
    }

    private void DrawGenderPresentationField(CreationFieldDto field)
    {
        string selected = textValues.ContainsKey(field.id)
            ? textValues[field.id]
            : "";
        float buttonSize = Mathf.Clamp(Screen.width * 0.32f, 104f, 180f);
        bool previousEnabled = GUI.enabled;
        GUI.enabled = previousEnabled && !requestInProgress;
        GUILayout.BeginHorizontal();
        GUILayout.FlexibleSpace();
        if (DrawGenderPresentationOption(
            "♂",
            "Male",
            selected == "male",
            buttonSize))
        {
            StartCoroutine(SetGenderPresentation(field.id, "male"));
        }
        GUILayout.Space(UiLayout.CurrentDensity.Spacing);
        if (DrawGenderPresentationOption(
            "♀",
            "Female",
            selected == "female",
            buttonSize))
        {
            StartCoroutine(SetGenderPresentation(field.id, "female"));
        }
        GUILayout.FlexibleSpace();
        GUILayout.EndHorizontal();
        GUI.enabled = previousEnabled;
        GUILayout.Label(
            "Choose a visual presentation. This does not change game rules.",
            CreationUiStyles.Caption);
    }

    private bool DrawGenderPresentationOption(
        string symbol,
        string label,
        bool selected,
        float buttonSize)
    {
        Color previousColor = GUI.backgroundColor;
        GUI.backgroundColor = selected ? CreationUiStyles.AccentColor : Color.white;
        bool clicked = CreationUiStyles.PresentationButton(
            new GUIContent(symbol + "\n" + label, label + " visual presentation"),
            GUILayout.Width(buttonSize),
            GUILayout.Height(buttonSize));
        GUI.backgroundColor = previousColor;
        return clicked;
    }

    private IEnumerator SetGenderPresentation(string fieldId, string value)
    {
        errorMessage = "";
        textValues[fieldId] = value;
        yield return UpdateField(JsonUtility.ToJson(
            new StringFieldRequestDto
            {
                field_id = fieldId,
                value = value
            }));
        if (!string.IsNullOrEmpty(errorMessage))
        {
            if (serverFieldValues.TryGetValue(fieldId, out var savedValue) &&
                !string.IsNullOrEmpty(savedValue.text_value))
            {
                textValues[fieldId] = savedValue.text_value;
            }
            else
            {
                textValues.Remove(fieldId);
            }
        }
    }

    private void DrawTrainedSkills(CreationFieldDto field)
    {
        foreach (var option in field.options ?? new CreationOptionDto[0])
        {
            string description = string.IsNullOrEmpty(option.detail)
                ? option.label
                : option.label + " (" + option.detail + ")";
            DrawChoiceOption(field, option, description);
        }
    }

    private void DrawFeatChoices(CreationFieldDto field)
    {
        showOnlyEligibleFeats = GUILayout.Toolbar(
            showOnlyEligibleFeats ? 1 : 0,
            new[] { "All feats", "Only eligible feats" },
            CreationUiStyles.Secondary) == 1;
        GUILayout.Label(
            showOnlyEligibleFeats
                ? "Feats with unmet or unsupported prerequisites are hidden."
                : "Unavailable feats remain visible with their requirements.");
        GUILayout.Label("Search feats", CreationUiStyles.FieldLabel);
        featSearchText = GUILayout.TextField(featSearchText, CreationUiStyles.Input);

        var selected = GetSelectedValues(field.id);
        var visibleOptions = new List<CreationOptionDto>();
        foreach (var option in field.options ?? new CreationOptionDto[0])
        {
            if (!string.IsNullOrWhiteSpace(featSearchText) &&
                (option.label ?? option.id).IndexOf(
                    featSearchText,
                    StringComparison.OrdinalIgnoreCase) < 0)
            {
                continue;
            }

            bool isSelected = selected.Contains(option.id);
            if (showOnlyEligibleFeats &&
                HasFeatPrerequisiteFailures(option) &&
                !isSelected)
            {
                continue;
            }
            visibleOptions.Add(option);
        }

        if (FindVisibleFeat(visibleOptions, inspectedFeatId) == null)
        {
            inspectedFeatId = visibleOptions.Count > 0
                ? visibleOptions[0].id
                : "";
        }

        bool sideBySide = UiLayout.CurrentDensity.SideBySide;
        float listWidth = Mathf.Clamp((Screen.width - 90f) * 0.38f, 320f, 430f);
        if (sideBySide)
        {
            GUILayout.BeginHorizontal();
        }

        GUILayout.BeginVertical(
            GUI.skin.box,
            GUILayout.MinWidth(280f),
            sideBySide
                ? GUILayout.Width(listWidth)
                : GUILayout.ExpandWidth(true));
        float listHeight = UiLayout.BodyListHeight(
            sideBySide ? 0.62f : 0.42f,
            sideBySide ? 200f : 150f,
            sideBySide ? 560f : 300f);
        featListScrollPosition = GUILayout.BeginScrollView(
            featListScrollPosition,
            GUILayout.Height(Mathf.Max(160f, listHeight)));
        foreach (var option in visibleOptions)
        {
            bool isInspected = option.id == inspectedFeatId;
            bool isSelected = selected.Contains(option.id);
            var statuses = GetFeatRequirementStatuses(option);
            string rowLabel = option.label +
                (isSelected ? "  [Selected]" : "") +
                (statuses.Exists(status =>
                    status.State != FeatRequirementState.Met)
                    ? "  [Unavailable]"
                    : "");
            if (GUILayout.Toggle(
                isInspected,
                rowLabel,
                CreationUiStyles.Selection) && !isInspected)
            {
                inspectedFeatId = option.id;
            }
        }
        if (visibleOptions.Count == 0)
        {
            GUILayout.Label("No feats match the current filter.");
        }
        GUILayout.EndScrollView();
        GUILayout.EndVertical();

        if (sideBySide)
        {
            GUILayout.BeginVertical(GUI.skin.box, GUILayout.MinWidth(360f));
            DrawInspectedFeat(field, visibleOptions, selected);
            GUILayout.EndVertical();
            GUILayout.EndHorizontal();
        }
        else
        {
            GUILayout.Space(8);
            GUILayout.BeginVertical(GUI.skin.box);
            DrawInspectedFeat(field, visibleOptions, selected);
            GUILayout.EndVertical();
        }
        if (field.max_selections > 0)
        {
            GUILayout.Label(
                "Selected: " + selected.Count + " / " + field.max_selections,
                CreationUiStyles.FieldLabel);
        }
    }

    private static CreationOptionDto FindVisibleFeat(
        List<CreationOptionDto> options,
        string featId)
    {
        return options.Find(option => option.id == featId);
    }

    private void DrawInspectedFeat(
        CreationFieldDto field,
        List<CreationOptionDto> visibleOptions,
        HashSet<string> selected)
    {
        var option = FindVisibleFeat(visibleOptions, inspectedFeatId);
        if (option == null)
        {
            GUILayout.Label("Select a feat to inspect its details.");
            return;
        }

        GUILayout.Label(option.label, CreationUiStyles.Title);
        GUILayout.Label(string.IsNullOrWhiteSpace(option.description)
            ? "No concise description is available for this feat."
            : option.description,
            WrappedDetailStyle());

        GUILayout.Space(8);
        GUILayout.Label("Requirements", CreationUiStyles.Section);
        var statuses = GetFeatRequirementStatuses(option);
        if (statuses.Count == 0)
        {
            GUILayout.Label("No prerequisites.");
        }
        foreach (var status in statuses)
        {
            var previousColor = GUI.contentColor;
            if (status.State == FeatRequirementState.Unmet)
            {
                GUI.contentColor = new Color(1f, 0.3f, 0.28f);
            }
            else if (status.State == FeatRequirementState.CannotVerify)
            {
                GUI.contentColor = new Color(1f, 0.72f, 0.35f);
            }
            string stateLabel = status.State == FeatRequirementState.Met
                ? "MET"
                : status.State == FeatRequirementState.Unmet
                    ? "UNMET"
                    : "CANNOT VERIFY";
            GUILayout.Label(stateLabel + " - " + status.Description,
                WrappedDetailStyle());
            GUI.contentColor = previousColor;
        }

        bool isSelected = selected.Contains(option.id);
        bool hasFailures = HasFeatPrerequisiteFailures(option);
        bool previousEnabled = GUI.enabled;
        bool atSelectionLimit = !isSelected &&
            field.max_selections > 0 &&
            selected.Count >= field.max_selections;
        GUI.enabled = previousEnabled && (isSelected || (!hasFailures && !atSelectionLimit));
        string actionLabel = isSelected ? "Remove feat" : "Add feat";
        if (CreationUiStyles.TertiaryButton(actionLabel))
        {
            if (isSelected)
            {
                selected.Remove(option.id);
            }
            else
            {
                selected.Add(option.id);
            }
        }
        GUI.enabled = previousEnabled;
        if (!isSelected && hasFailures)
        {
            GUILayout.Label("This feat cannot be added until its requirements are met.");
        }
        else if (!isSelected && atSelectionLimit)
        {
            GUILayout.Label("The maximum number of feats for this character has been selected.");
        }
    }

    private List<string> GetFeatPrerequisiteFailures(CreationOptionDto option)
    {
        var blockers = new List<string>();
        foreach (var status in GetFeatRequirementStatuses(option))
        {
            if (status.State != FeatRequirementState.Met)
            {
                blockers.Add(status.Description);
            }
        }
        return blockers;
    }

    private bool HasFeatPrerequisiteFailures(CreationOptionDto option)
    {
        return GetFeatPrerequisiteFailures(option).Count > 0;
    }

    private List<FeatRequirementStatus> GetFeatRequirementStatuses(
        CreationOptionDto option)
    {
        var statuses = new List<FeatRequirementStatus>();
        foreach (var prerequisite in option.prerequisites
            ?? new CreationPrerequisiteDto[0])
        {
            int currentValue;
            FeatRequirementState state;
            if (IsAbilityId(prerequisite.rule))
            {
                string score = textValues.TryGetValue(
                    prerequisite.rule,
                    out var rawScore) ? rawScore : "";
                state = int.TryParse(score, out currentValue) &&
                    currentValue >= prerequisite.minimum
                    ? FeatRequirementState.Met
                    : FeatRequirementState.Unmet;
            }
            else if (prerequisite.rule == "feat")
            {
                state = GetSelectedValues("feats").Contains(
                    prerequisite.definition_id)
                    ? FeatRequirementState.Met
                    : FeatRequirementState.Unmet;
            }
            else if (prerequisite.rule == "skill")
            {
                float currentRanks = skillRankValues.TryGetValue(
                    prerequisite.skill_id,
                    out var ranks) ? ranks : 0f;
                state = currentRanks >= prerequisite.minimum
                    ? FeatRequirementState.Met
                    : FeatRequirementState.Unmet;
            }
            else
            {
                state = FeatRequirementState.CannotVerify;
            }

            statuses.Add(new FeatRequirementStatus
            {
                Description = GetFeatRequirementDescription(prerequisite),
                State = state
            });
        }
        return statuses;
    }

    private static string GetFeatRequirementDescription(
        CreationPrerequisiteDto prerequisite)
    {
        if (!string.IsNullOrWhiteSpace(prerequisite.description))
        {
            return prerequisite.description;
        }
        if (prerequisite.rule == "feat")
        {
            return prerequisite.definition_id ?? "Required feat";
        }
        if (prerequisite.rule == "skill")
        {
            return (prerequisite.skill_id ?? "Required skill") + " " +
                prerequisite.minimum + " rank(s)";
        }
        if (IsAbilityId(prerequisite.rule))
        {
            return prerequisite.rule + " " + prerequisite.minimum;
        }
        return "Unsupported prerequisite: " + prerequisite.rule;
    }

    private static GUIStyle WrappedDetailStyle()
    {
        return new GUIStyle(CreationUiStyles.Body)
        {
            wordWrap = true,
            stretchWidth = true
        };
    }

    private static string FormatCurrency(int amount, ShopCurrencyDto currency)
    {
        if (currency == null || currency.denominations == null || currency.denominations.Length == 0)
        {
            return amount + " " + (currency != null ? currency.abbreviation : "gp");
        }

        long remaining = Math.Abs((long)amount);
        var parts = new List<string>();
        foreach (var denomination in currency.denominations)
        {
            if (denomination == null || denomination.value <= 0)
            {
                continue;
            }
            long count = remaining / denomination.value;
            if (count > 0)
            {
                parts.Add(count + " " + denomination.abbreviation);
                remaining %= denomination.value;
            }
        }
        if (parts.Count == 0)
        {
            parts.Add("0 " + currency.abbreviation);
        }
        return (amount < 0 ? "-" : "") + string.Join(" ", parts);
    }

    private static bool IsAbilityId(string rule)
    {
        switch (rule)
        {
            case "strength":
            case "dexterity":
            case "constitution":
            case "intelligence":
            case "wisdom":
            case "charisma":
                return true;
            default:
                return false;
        }
    }

    private void DrawEquipmentShop(CreationFieldDto field)
    {
        var shop = draft.equipment_shop;
        if (shop == null)
        {
            GUILayout.Label("Equipment shop unavailable.");
            return;
        }

        if (shop.data_status == "provisional")
        {
            GUILayout.BeginVertical(GUI.skin.box);
            GUILayout.Label("WARNING: This ruleset uses provisional equipment and starting wealth data. " +
                (string.IsNullOrEmpty(shop.data_note) ? "Values require verification against official rulebooks." : shop.data_note));
            GUILayout.EndVertical();
            GUILayout.Space(6);
        }

        var state = shop.state;
        bool hasChosenWealth = state != null && !string.IsNullOrEmpty(state.wealth_method);
        bool sideBySide = UiLayout.CurrentDensity.SideBySide;

        GUILayout.BeginVertical(GUI.skin.box);
        if (!hasChosenWealth)
        {
            GUILayout.Label(
                "Choose Starting Wealth (" + (shop.wealth_definition_type ?? "class") + "):",
                CreationUiStyles.Title);
            if (sideBySide)
            {
                GUILayout.BeginHorizontal();
            }
            if (CreationUiStyles.SecondaryButton(
                CreationIcons.ActionContent(CreationIcons.Buy, "Roll Starting Wealth")))
            {
                StartCoroutine(ChooseStartingWealth("roll"));
            }
            if (CreationUiStyles.SecondaryButton("Average Starting Wealth"))
            {
                StartCoroutine(ChooseStartingWealth("average"));
            }
            if (sideBySide)
            {
                GUILayout.EndHorizontal();
            }
        }
        else
        {
            if (sideBySide)
            {
                GUILayout.BeginHorizontal();
            }
            else
            {
                GUILayout.BeginVertical();
            }
            GUILayout.Label(
                "Wealth Method: " + state.wealth_method.ToUpperInvariant(),
                CreationUiStyles.Caption);
            GUILayout.Label(
                "Starting Budget: " + FormatCurrency(state.starting_wealth, shop.currency),
                CreationUiStyles.Body);
            GUILayout.Label(
                "Remaining: " + FormatCurrency(state.remaining_wealth, shop.currency),
                CreationUiStyles.Status);
            if (state.wealth_roll != null && state.wealth_roll.Length > 0)
            {
                GUILayout.Label(
                    "Rolled: [" + string.Join(", ", state.wealth_roll) + "]",
                    CreationUiStyles.Caption);
            }
            if (sideBySide)
            {
                GUILayout.EndHorizontal();
            }
            else
            {
                GUILayout.EndVertical();
            }
        }
        GUILayout.EndVertical();
        CreationUiStyles.DrawDivider(4f);

        float shopLayoutWidth = Mathf.Min(Screen.width - 90f, 1100f);
        if (sideBySide)
        {
            GUILayout.BeginHorizontal();
        }

        // Left column: Shop Catalog & Item Detail
        GUILayout.BeginVertical(
            GUI.skin.box,
            GUILayout.MinWidth(320f),
            sideBySide ? GUILayout.Width(shopLayoutWidth * 0.58f) : GUILayout.ExpandWidth(true));

        GUILayout.Label(
            "Equipment Shop (" + (shop.catalog != null ? shop.catalog.Length : 0) + " items)",
            CreationUiStyles.Title);
        GUILayout.Label("Search item name or details", CreationUiStyles.Caption);
        string updatedSearchText = GUILayout.TextField(shopSearchText);
        if (updatedSearchText != shopSearchText)
        {
            shopSearchText = updatedSearchText;
            shopCatalogPage = 0;
        }

        int catalogCount = shop.catalog != null ? shop.catalog.Length : 0;
        int matchingCount = 0;
        if (shop.catalog != null)
        {
            foreach (var item in shop.catalog)
            {
                if (MatchesShopSearch(item, shopSearchText))
                {
                    matchingCount++;
                }
            }
        }
        int pageCount = Mathf.Max(
            1,
            Mathf.CeilToInt(matchingCount / (float)ShopCatalogPageSize));
        shopCatalogPage = Mathf.Clamp(shopCatalogPage, 0, pageCount - 1);
        GUILayout.Label(
            "Showing " + matchingCount + " matching items",
            CreationUiStyles.Caption);
        if (pageCount > 1)
        {
            bool paginationWasEnabled = GUI.enabled;
            GUILayout.BeginHorizontal();
            GUI.enabled = paginationWasEnabled && shopCatalogPage > 0;
            if (CreationUiStyles.SecondaryButton("Previous"))
            {
                shopCatalogPage--;
            }
            GUI.enabled = paginationWasEnabled && shopCatalogPage < pageCount - 1;
            if (CreationUiStyles.SecondaryButton(
                "Next (" + (shopCatalogPage + 1) + "/" + pageCount + ")"))
            {
                shopCatalogPage++;
            }
            GUI.enabled = paginationWasEnabled;
            GUILayout.EndHorizontal();
        }
        float catalogHeight = UiLayout.BodyListHeight(
            sideBySide ? 0.58f : 0.4f,
            sideBySide ? 200f : 140f,
            sideBySide ? 520f : 280f);
        shopListScrollPosition = GUILayout.BeginScrollView(
            shopListScrollPosition,
            GUILayout.Height(catalogHeight));

        ShopItemDto selectedItem = null;
        int matchingIndex = 0;
        int visibleCount = 0;
        if (shop.catalog != null)
        {
            foreach (var item in shop.catalog)
            {
                if (!MatchesShopSearch(item, shopSearchText))
                {
                    continue;
                }
                if (matchingIndex < shopCatalogPage * ShopCatalogPageSize)
                {
                    matchingIndex++;
                    continue;
                }
                if (visibleCount >= ShopCatalogPageSize)
                {
                    break;
                }
                matchingIndex++;
                visibleCount++;
                if (item.id == selectedShopItemId || (string.IsNullOrEmpty(selectedShopItemId) && item.id == hoveredShopItemId))
                {
                    selectedItem = item;
                }

                GUILayout.BeginVertical(GUI.skin.box);
                GUILayout.BeginHorizontal();
                var texture = LoadItemTexture(item.image_asset);
                GUILayout.Label(texture, GUILayout.Width(40), GUILayout.Height(40));
                GUILayout.BeginVertical();
                GUILayout.Label(
                    item.name + " (" + FormatCurrency(item.cost, shop.currency) + ")",
                    CreationUiStyles.FieldLabel);
                if (!string.IsNullOrEmpty(item.description))
                {
                    GUILayout.Label(item.description, WrappedDetailStyle());
                }
                GUILayout.EndVertical();
                bool canAfford = hasChosenWealth && state.remaining_wealth >= item.cost;
                bool previousEnabled = GUI.enabled;
                GUI.enabled = previousEnabled && canAfford && !requestInProgress;
                string buyLabel = "Buy (" + FormatCurrency(item.cost, shop.currency) + ")";
                if (sideBySide)
                {
                    GUILayout.FlexibleSpace();
                    if (CreationUiStyles.TertiaryButton(
                        CreationIcons.ActionContent(CreationIcons.Buy, buyLabel),
                        GUILayout.Width(128)))
                    {
                        StartCoroutine(PurchaseEquipmentItem(item.id));
                    }
                }
                GUI.enabled = previousEnabled;
                GUILayout.EndHorizontal();
                if (!sideBySide)
                {
                    GUI.enabled = previousEnabled && canAfford && !requestInProgress;
                    if (CreationUiStyles.TertiaryButton(
                        CreationIcons.ActionContent(CreationIcons.Buy, buyLabel),
                        GUILayout.ExpandWidth(true)))
                    {
                        StartCoroutine(PurchaseEquipmentItem(item.id));
                    }
                    GUI.enabled = previousEnabled;
                }
                GUILayout.EndVertical();

                Rect itemRect = GUILayoutUtility.GetLastRect();
                if (Event.current.type == EventType.Repaint && itemRect.Contains(Event.current.mousePosition))
                {
                    hoveredShopItemId = item.id;
                }
                if (Event.current.type == EventType.MouseDown && itemRect.Contains(Event.current.mousePosition))
                {
                    selectedShopItemId = item.id;
                }
            }
        }
        GUILayout.EndScrollView();
        if (matchingCount == 0)
        {
            GUILayout.Label("No equipment matches this search.", CreationUiStyles.Caption);
        }

        var ownedItems = state != null && state.items != null ? state.items : new EquipmentItemInstanceDto[0];
        var slotNames = new List<string> { "main_hand", "off_hand", "body" };
        foreach (var it in ownedItems)
        {
            if (!string.IsNullOrEmpty(it.slot) && !slotNames.Contains(it.slot))
            {
                slotNames.Add(it.slot);
            }
        }

        GUILayout.Space(8);
        GUILayout.Label("Character Loadout", CreationUiStyles.Title);

        foreach (var slotName in slotNames)
        {
            EquipmentItemInstanceDto equippedInstance = null;
            foreach (var it in ownedItems)
            {
                if (it.slot == slotName)
                {
                    equippedInstance = it;
                    break;
                }
            }

            if (sideBySide)
            {
                GUILayout.BeginHorizontal(GUI.skin.box);
                GUILayout.Label(slotName + ":", CreationUiStyles.FieldLabel, GUILayout.Width(90));
            }
            else
            {
                GUILayout.BeginVertical(GUI.skin.box);
                GUILayout.Label(slotName + ":", CreationUiStyles.FieldLabel);
            }
            if (equippedInstance != null)
            {
                string itemName = GetItemDisplayName(equippedInstance.item_id, shop);
                GUILayout.Label(itemName);
                if (sideBySide)
                {
                    GUILayout.FlexibleSpace();
                }
                if (CreationUiStyles.TertiaryButton(
                    CreationIcons.ActionContent(CreationIcons.Equip, "Unequip"),
                    sideBySide
                        ? new[] { GUILayout.Width(96) }
                        : new[] { GUILayout.ExpandWidth(true) }))
                {
                    StartCoroutine(UnequipEquipmentItem(equippedInstance.instance_id));
                }
            }
            else
            {
                GUILayout.Label("[Empty]");
            }
            if (sideBySide)
            {
                GUILayout.EndHorizontal();
            }
            else
            {
                GUILayout.EndVertical();
            }
        }

        GUILayout.Space(8);
        GUILayout.Label("Backpack", CreationUiStyles.Title);

        var backpackItems = new List<EquipmentItemInstanceDto>();
        foreach (var it in ownedItems)
        {
            if (string.IsNullOrEmpty(it.slot))
            {
                backpackItems.Add(it);
            }
        }

        if (backpackItems.Count == 0)
        {
            GUILayout.Label("Backpack is empty.");
        }
        else
        {
            float bpHeight = UiLayout.BodyListHeight(
                sideBySide ? 0.3f : 0.24f,
                sideBySide ? 120f : 100f,
                sideBySide ? 280f : 180f);
            backpackScrollPosition = GUILayout.BeginScrollView(
                backpackScrollPosition,
                GUILayout.Height(bpHeight));

            foreach (var bpItem in backpackItems)
            {
                string itemName = GetItemDisplayName(bpItem.item_id, shop);
                if (sideBySide)
                {
                    GUILayout.BeginHorizontal(GUI.skin.box);
                    GUILayout.Label(itemName);
                    GUILayout.FlexibleSpace();
                }
                else
                {
                    GUILayout.BeginVertical(GUI.skin.box);
                    GUILayout.Label(itemName, CreationUiStyles.FieldLabel);
                }
                var itemDef = FindShopItem(bpItem.item_id, shop);
                if (itemDef != null && itemDef.equipment_slots != null)
                {
                    foreach (var s in itemDef.equipment_slots)
                    {
                        if (CreationUiStyles.TertiaryButton(
                            CreationIcons.ActionContent(
                                CreationIcons.Equip,
                                "Equip (" + s + ")"),
                            sideBySide
                                ? new[] { GUILayout.Width(120) }
                                : new[] { GUILayout.ExpandWidth(true) }))
                        {
                            StartCoroutine(EquipEquipmentItem(bpItem.instance_id, s));
                        }
                    }
                }
                if (sideBySide)
                {
                    GUILayout.EndHorizontal();
                }
                else
                {
                    GUILayout.EndVertical();
                }
            }
            GUILayout.EndScrollView();
        }

        GUILayout.EndVertical();

        if (sideBySide)
        {
            GUILayout.Space(12);
        }

        GUILayout.BeginVertical(
            GUI.skin.box,
            GUILayout.MinWidth(280f),
            sideBySide ? GUILayout.Width(shopLayoutWidth * 0.38f) : GUILayout.ExpandWidth(true));

        if (selectedItem != null)
        {
            GUILayout.BeginVertical(GUI.skin.box);
            GUILayout.Label("Details: " + selectedItem.name, CreationUiStyles.Title);
            GUILayout.Label(
                "Cost: " + FormatCurrency(selectedItem.cost, shop.currency),
                CreationUiStyles.Body);
            if (selectedItem.equipment_slots != null && selectedItem.equipment_slots.Length > 0)
            {
                GUILayout.Label("Compatible Slots: " + string.Join(", ", selectedItem.equipment_slots));
            }
            if (!string.IsNullOrEmpty(selectedItem.description))
            {
                GUILayout.Label(selectedItem.description, WrappedDetailStyle());
            }
            if (selectedItem.details != null)
            {
                foreach (var detail in selectedItem.details)
                {
                    if (detail != null &&
                        !string.IsNullOrEmpty(detail.label) &&
                        !string.IsNullOrEmpty(detail.value))
                    {
                        GUILayout.Label(
                            detail.label + ": " + detail.value,
                            CreationUiStyles.Body);
                    }
                }
            }
            if (!string.IsNullOrEmpty(selectedItem.source_reference))
            {
                GUILayout.Label("Source: " + selectedItem.source_reference, WrappedDetailStyle());
            }
            GUILayout.EndVertical();
        }

        GUILayout.EndVertical();

        if (sideBySide)
        {
            GUILayout.EndHorizontal();
        }
    }

    private static bool MatchesShopSearch(ShopItemDto item, string searchText)
    {
        if (item == null || string.IsNullOrWhiteSpace(searchText))
        {
            return item != null;
        }
        if (ContainsShopSearchText(item.name, searchText) ||
            ContainsShopSearchText(item.description, searchText))
        {
            return true;
        }
        if (item.details == null)
        {
            return false;
        }
        foreach (var detail in item.details)
        {
            if (detail != null &&
                (ContainsShopSearchText(detail.label, searchText) ||
                 ContainsShopSearchText(detail.value, searchText)))
            {
                return true;
            }
        }
        return false;
    }

    private static bool ContainsShopSearchText(string value, string searchText)
    {
        return !string.IsNullOrEmpty(value) &&
            value.IndexOf(searchText.Trim(), StringComparison.OrdinalIgnoreCase) >= 0;
    }

    private Texture2D GetFallbackItemTexture()
    {
        if (fallbackItemTexture == null)
        {
            fallbackItemTexture = new Texture2D(32, 32);
            var pixels = new Color[32 * 32];
            Color baseColor = new Color(0.28f, 0.28f, 0.32f, 1f);
            Color borderColor = new Color(0.5f, 0.5f, 0.55f, 1f);
            for (int y = 0; y < 32; y++)
            {
                for (int x = 0; x < 32; x++)
                {
                    bool isBorder = x == 0 || x == 31 || y == 0 || y == 31;
                    pixels[y * 32 + x] = isBorder ? borderColor : baseColor;
                }
            }
            fallbackItemTexture.SetPixels(pixels);
            fallbackItemTexture.Apply();
        }
        return fallbackItemTexture;
    }

    private Texture2D LoadItemTexture(string imageAsset)
    {
        if (!string.IsNullOrEmpty(imageAsset))
        {
            var tex = Resources.Load<Texture2D>(ResourcePath(imageAsset));
            if (tex != null)
            {
                return tex;
            }
        }
        return GetFallbackItemTexture();
    }

    private static string GetItemDisplayName(string itemId, EquipmentShopDto shop)
    {
        var item = FindShopItem(itemId, shop);
        return item != null ? item.name : itemId;
    }

    private static ShopItemDto FindShopItem(string itemId, EquipmentShopDto shop)
    {
        if (shop?.catalog == null)
        {
            return null;
        }
        foreach (var item in shop.catalog)
        {
            if (item.id == itemId)
            {
                return item;
            }
        }
        return null;
    }

    private void DrawPortraitField(CreationFieldDto field)
    {
        portraitFieldId = field.id;
        string reference = CurrentPortraitReference(field.id);
        var entry = FindPortraitEntry(reference);
        var generation = draft != null ? draft.portrait_generation : null;
        var configuration = generation != null ? generation.configuration : null;
        var candidate = generation != null
            ? NormalizeCandidate(generation.candidate)
            : null;
        var applied = generation != null
            ? NormalizeAppliedPortrait(generation.applied)
            : null;
        bool selectedGenerated =
            applied != null && applied.reference == reference;
        if (!string.IsNullOrEmpty(reference) &&
            entry == null &&
            !selectedGenerated &&
            !reference.StartsWith("generated-portrait:", StringComparison.Ordinal))
        {
            ReportMissingPortraitReference(reference, "no bundled catalog entry");
        }

        GUILayout.BeginVertical(GUI.skin.box);
        GUILayout.BeginHorizontal();
        GUILayout.Label(
            entry != null
                ? LoadPortraitTexture(entry.Portrait)
                : selectedGenerated && appliedGeneratedPortraitTexture != null
                    ? appliedGeneratedPortraitTexture
                    : GetFallbackPortraitTexture(),
            GUILayout.Width(76f),
            GUILayout.Height(96f));
        GUILayout.BeginVertical();
        GUILayout.Label(
            entry != null
                ? entry.Portrait.name
                : selectedGenerated
                    ? "Generated portrait"
                : string.IsNullOrEmpty(reference)
                    ? "No portrait selected"
                    : "Selected portrait unavailable",
            CreationUiStyles.Body);
        if (entry != null)
        {
            GUILayout.Label(entry.Pack.name, CreationUiStyles.Caption);
            if (CreationUiStyles.TertiaryButton(
                portraitDetailsExpanded ? "Hide portrait details" : "Portrait details"))
            {
                portraitDetailsExpanded = !portraitDetailsExpanded;
            }
        }
        else if (selectedGenerated && CreationUiStyles.TertiaryButton(
            portraitDetailsExpanded ? "Hide portrait details" : "Portrait details"))
        {
            portraitDetailsExpanded = !portraitDetailsExpanded;
        }
        else if (!string.IsNullOrEmpty(reference))
        {
            GUILayout.Label(reference, CreationUiStyles.Caption);
        }
        if (CreationUiStyles.SecondaryButton("Choose portrait"))
        {
            portraitFieldId = field.id;
            portraitSelectionReference = reference;
            portraitSearchText = "";
            portraitGalleryScrollPosition = Vector2.zero;
            failedGeneratedPortraitUrls.Clear();
            errorMessage = "";
            portraitPickerOpen = true;
        }
        bool previousEnabled = GUI.enabled;
        GUI.enabled = previousEnabled && !requestInProgress;
        if (candidate != null)
        {
            if (CreationUiStyles.SecondaryButton("Review generated portrait"))
            {
                portraitGenerationState = PortraitGenerationState.CandidatePreview;
            }
        }
        else
        {
            GUI.enabled = previousEnabled &&
                configuration != null &&
                configuration.comfyui_configured &&
                !requestInProgress;
            if (CreationUiStyles.SecondaryButton("Generate portrait"))
            {
                portraitFieldId = field.id;
                errorMessage = "";
                portraitGenerationState = PortraitGenerationState.Composer;
                portraitGenerationScrollPosition = Vector2.zero;
            }
        }
        GUI.enabled = previousEnabled;
        GUILayout.EndVertical();
        GUILayout.EndHorizontal();
        if (entry != null && portraitDetailsExpanded)
        {
            GUILayout.Label(
                entry.Pack.name + " " + entry.Pack.version,
                CreationUiStyles.Caption);
            GUILayout.Label(
                "Source: " + WrapPortraitPath(entry.Portrait.source),
                CreationUiStyles.Caption);
            GUILayout.Label(
                "Attribution: " + entry.Portrait.attribution,
                CreationUiStyles.Caption);
            GUILayout.Label(
                "License: " + entry.Portrait.license + " | " +
                WrapPortraitPath(entry.Portrait.license_url),
                CreationUiStyles.Caption);
        }
        else if (selectedGenerated && portraitDetailsExpanded)
        {
            DrawGeneratedPortraitProvenance(applied.provenance);
        }
        if (candidate != null)
        {
            if (candidatePortraitTexture == null)
            {
                GUILayout.Label("Loading portrait preview...", CreationUiStyles.Caption);
            }
            DrawPortraitCandidate(candidate, field.id);
        }
        GUILayout.EndVertical();
    }

    private void DrawPortraitGenerationOverlay()
    {
        var screenRect = new Rect(0f, 0f, Screen.width, Screen.height);
        Color previousColor = GUI.color;
        GUI.color = new Color(0.035f, 0.03f, 0.04f, 0.97f);
        GUI.DrawTexture(screenRect, Texture2D.whiteTexture);
        GUI.color = previousColor;
        GUI.Box(screenRect, GUIContent.none, CreationUiStyles.Frame);

        float margin = Screen.width < UiLayout.SmMax ? 8f : 16f;
        float contentWidth = Mathf.Max(0f, Screen.width - 2f * margin);
        const float footerHeight = 72f;
        float contentHeight = Mathf.Max(
            0f,
            Screen.height - 2f * margin - footerHeight);
        GUILayout.BeginArea(new Rect(margin, margin, contentWidth, contentHeight));
        GUILayout.BeginVertical(GUI.skin.box);
        GUILayout.Label(
            portraitGenerationState == PortraitGenerationState.CandidatePreview
                ? "Generated portrait"
                : "Generate a portrait",
            CreationUiStyles.Title);
        if (!string.IsNullOrEmpty(errorMessage))
        {
            GUILayout.Label(errorMessage, ErrorStyle());
        }
        if (portraitGenerationState == PortraitGenerationState.Composer)
        {
            portraitGenerationScrollPosition = GUILayout.BeginScrollView(
                portraitGenerationScrollPosition,
                false,
                true,
                GUILayout.ExpandHeight(true));
            DrawPortraitGenerationComposer();
            GUILayout.EndScrollView();
        }
        else if (portraitGenerationState == PortraitGenerationState.Progress)
        {
            DrawPortraitGenerationProgress();
        }
        else if (portraitGenerationState == PortraitGenerationState.CandidatePreview)
        {
            var generation = draft != null ? draft.portrait_generation : null;
            var candidate = generation != null
                ? NormalizeCandidate(generation.candidate)
                : null;
            DrawPortraitCandidateOverlay(candidate);
        }
        GUILayout.EndVertical();
        GUILayout.EndArea();

        GUILayout.BeginArea(new Rect(
            margin,
            Screen.height - margin - footerHeight,
            contentWidth,
            footerHeight));
        GUILayout.BeginHorizontal();
        bool previousEnabled = GUI.enabled;
        var currentGeneration = draft != null ? draft.portrait_generation : null;
        var currentCandidate = currentGeneration != null
            ? NormalizeCandidate(currentGeneration.candidate)
            : null;
        if (portraitGenerationState == PortraitGenerationState.Composer)
        {
            GUI.enabled = previousEnabled && !requestInProgress;
            if (CreationUiStyles.TertiaryButton("Close"))
            {
                portraitGenerationState = PortraitGenerationState.Closed;
                errorMessage = "";
            }
            GUILayout.FlexibleSpace();
            var configuration = currentGeneration != null
                ? currentGeneration.configuration
                : null;
            GUI.enabled = previousEnabled &&
                !requestInProgress &&
                configuration != null &&
                configuration.comfyui_configured;
            if (CreationUiStyles.PrimaryButton("Generate portrait"))
            {
                portraitGenerationState = PortraitGenerationState.Progress;
                StartCoroutine(GeneratePortrait(portraitFieldId));
            }
        }
        else if (portraitGenerationState == PortraitGenerationState.CandidatePreview &&
            currentCandidate != null &&
            Screen.width >= UiLayout.MdMax)
        {
            GUILayout.FlexibleSpace();
            GUI.enabled = previousEnabled &&
                !requestInProgress &&
                candidatePortraitTexture != null;
            if (CreationUiStyles.SecondaryButton("Use"))
            {
                StartCoroutine(UsePortraitCandidate(
                    currentCandidate.candidate_id,
                    portraitFieldId));
            }
            if (CreationUiStyles.TertiaryButton("Discard"))
            {
                StartCoroutine(DiscardPortraitCandidate(currentCandidate.candidate_id));
            }
        }
        GUI.enabled = previousEnabled;
        GUILayout.EndHorizontal();
        GUILayout.EndArea();
    }

    private void DrawPortraitGenerationProgress()
    {
        GUILayout.FlexibleSpace();
        GUILayout.Label(
            savingAppearanceForPortrait
                ? "Saving appearance details before portrait generation..."
                : "Generating portrait with ComfyUI...",
            CreationUiStyles.Status);
        GUILayout.FlexibleSpace();
    }

    private void DrawPortraitCandidateOverlay(GeneratedPortraitDto candidate)
    {
        if (candidate == null)
        {
            GUILayout.Label(
                "The pending generated portrait is no longer available.",
                CreationUiStyles.Body);
            return;
        }
        bool mobileLayout = Screen.width < UiLayout.MdMax;
        if (mobileLayout)
        {
            GUILayout.Label(
                "< Swipe left: discard     Swipe right: use >",
                CreationUiStyles.Section);
        }
        Rect imageRect = GUILayoutUtility.GetRect(
            100f,
            100f,
            GUILayout.ExpandWidth(true),
            GUILayout.ExpandHeight(true));
        HandleCandidatePreviewTouch(imageRect, candidate);
        if (candidatePortraitTexture != null)
        {
            GUI.DrawTexture(
                imageRect,
                candidatePortraitTexture,
                ScaleMode.ScaleToFit,
                true);
        }
        else
        {
            GUI.Label(
                imageRect,
                "Loading portrait preview...",
                CreationUiStyles.Status);
        }
        GUILayout.Label(
            candidate.provenance != null
                ? candidate.provenance.description
                : "",
            CreationUiStyles.Caption);
    }

    private void HandleCandidatePreviewTouch(
        Rect imageRect,
        GeneratedPortraitDto candidate)
    {
        if (Screen.width >= UiLayout.MdMax ||
            portraitGenerationState != PortraitGenerationState.CandidatePreview ||
            candidate == null ||
            candidatePortraitTexture == null ||
            candidatePortraitId != candidate.candidate_id ||
            requestInProgress)
        {
            candidateSwipeFingerId = -1;
            return;
        }
        for (int index = 0; index < Input.touchCount; index++)
        {
            Touch touch = Input.GetTouch(index);
            Vector2 guiPosition = new Vector2(
                touch.position.x,
                Screen.height - touch.position.y);
            if (touch.phase == TouchPhase.Began)
            {
                if (imageRect.Contains(guiPosition))
                {
                    candidateSwipeFingerId = touch.fingerId;
                    candidateSwipeStartPosition = guiPosition;
                }
                continue;
            }
            if (touch.fingerId != candidateSwipeFingerId)
            {
                continue;
            }
            if (touch.phase == TouchPhase.Canceled)
            {
                candidateSwipeFingerId = -1;
                continue;
            }
            if (touch.phase != TouchPhase.Ended)
            {
                continue;
            }

            Vector2 displacement = guiPosition - candidateSwipeStartPosition;
            candidateSwipeFingerId = -1;
            float horizontalDistance = Mathf.Abs(displacement.x);
            float minimumDistance = Mathf.Max(72f, Screen.width * 0.18f);
            if (horizontalDistance < minimumDistance ||
                horizontalDistance <= Mathf.Abs(displacement.y) * 1.25f)
            {
                continue;
            }
            if (displacement.x > 0f)
            {
                StartCoroutine(UsePortraitCandidate(
                    candidate.candidate_id,
                    portraitFieldId));
            }
            else
            {
                StartCoroutine(DiscardPortraitCandidate(candidate.candidate_id));
            }
            return;
        }
    }

    private void DrawPortraitGenerationComposer()
    {
        var generation = draft != null ? draft.portrait_generation : null;
        var configuration = generation != null ? generation.configuration : null;
        GUILayout.Label("Optional image description", CreationUiStyles.FieldLabel);
        portraitGenerationDescription = GUILayout.TextArea(
            portraitGenerationDescription,
            CreationUiStyles.Input,
            GUILayout.ExpandWidth(true),
            GUILayout.Height(96f));
        GUILayout.Label(
            portraitGenerationDescription.Length + " / 1000 characters",
            CreationUiStyles.Caption);
        if (configuration != null && configuration.comfyui_configured)
        {
            GUILayout.Label(
                "ComfyUI: " + configuration.comfyui_destination +
                (string.IsNullOrEmpty(configuration.comfyui_workflow)
                    ? ""
                    : " · " + configuration.comfyui_workflow),
                CreationUiStyles.Caption);
        }
        else
        {
            GUILayout.Label(
                "ComfyUI is not configured. Restart the local service with " +
                "--comfyui-workflow to enable portrait generation.",
                CreationUiStyles.Caption);
        }
        GUILayout.Label(
            configuration != null && configuration.ollama_enabled
                ? "Ollama prompt refinement: enabled (" +
                    configuration.ollama_model + " at " +
                    configuration.ollama_destination + ")."
                : "Ollama prompt refinement: disabled.",
            CreationUiStyles.Caption);
        GUILayout.Label(
            "On request, your description and selected race/species, class/career/" +
            "homeworld/origin, gear, and appearance choices are sent to the configured " +
            "services. Ability scores and skill ranks are excluded.",
            CreationUiStyles.Caption);
        string genderPresentation = draft != null &&
            draft.draft != null &&
            draft.draft.presentation != null
                ? draft.draft.presentation.gender_presentation
                : null;
        if (!string.IsNullOrEmpty(genderPresentation))
        {
            GUILayout.Label(
                "Visual gender presentation sent: " + genderPresentation + ".",
                CreationUiStyles.Caption);
        }
    }

    private void DrawGeneratedPortraitProvenance(
        GeneratedPortraitProvenanceDto provenance)
    {
        if (provenance == null)
        {
            GUILayout.Label("Generation provenance is unavailable.", CreationUiStyles.Caption);
            return;
        }
        GUILayout.Label("Source: " + provenance.source, CreationUiStyles.Caption);
        GUILayout.Label("Workflow: " + provenance.workflow, CreationUiStyles.Caption);
        GUILayout.Label("Image model: " + provenance.image_model, CreationUiStyles.Caption);
        if (!string.IsNullOrEmpty(provenance.ollama_model))
        {
            GUILayout.Label("Prompt model: " + provenance.ollama_model, CreationUiStyles.Caption);
            GUILayout.Label(
                "Prompt model terms: " + provenance.ollama_terms,
                CreationUiStyles.Caption);
        }
        GUILayout.Label("Source/usage terms: " + provenance.source_terms, CreationUiStyles.Caption);
        if (!string.IsNullOrEmpty(provenance.description))
        {
            GUILayout.Label("Description: " + provenance.description, CreationUiStyles.Caption);
        }
    }

    private void DrawPortraitCandidate(GeneratedPortraitDto candidate, string fieldId)
    {
        GUILayout.BeginVertical(GUI.skin.box);
        GUILayout.Label("Portrait preview", CreationUiStyles.Section);
        GUILayout.BeginHorizontal();
        GUILayout.Label(
            candidatePortraitTexture != null
                ? candidatePortraitTexture
                : GetFallbackPortraitTexture(),
            GUILayout.Width(76f),
            GUILayout.Height(96f));
        GUILayout.BeginVertical();
        GUILayout.Label("Candidate portrait", CreationUiStyles.Body);
        DrawGeneratedPortraitProvenance(candidate.provenance);
        GUILayout.BeginHorizontal();
        bool previousEnabled = GUI.enabled;
        GUI.enabled = previousEnabled && !requestInProgress;
        if (CreationUiStyles.SecondaryButton("Use"))
        {
            StartCoroutine(UsePortraitCandidate(candidate.candidate_id, fieldId));
        }
        if (CreationUiStyles.TertiaryButton("Discard"))
        {
            StartCoroutine(DiscardPortraitCandidate(candidate.candidate_id));
        }
        GUI.enabled = previousEnabled;
        GUILayout.EndHorizontal();
        GUILayout.EndVertical();
        GUILayout.EndHorizontal();
        GUILayout.EndVertical();
    }

    private string CurrentPortraitReference(string fieldId)
    {
        if (textValues.TryGetValue(fieldId, out var localValue))
        {
            return localValue;
        }
        if (serverFieldValues.TryGetValue(fieldId, out var serverValue))
        {
            return serverValue.text_value ?? "";
        }
        return "";
    }

    private void DrawPortraitPickerOverlay()
    {
        var screenRect = new Rect(0f, 0f, Screen.width, Screen.height);
        Color previousColor = GUI.color;
        GUI.color = new Color(0.035f, 0.03f, 0.04f, 0.97f);
        GUI.DrawTexture(screenRect, Texture2D.whiteTexture);
        GUI.color = previousColor;
        GUI.Box(screenRect, GUIContent.none, CreationUiStyles.Frame);

        float margin = Screen.width < UiLayout.SmMax ? 8f : 16f;
        float contentWidth = Mathf.Max(0f, Screen.width - 2f * margin);
        float innerContentWidth = Mathf.Max(0f, contentWidth - 32f);
        const float footerHeight = 56f;
        float contentHeight = Mathf.Max(
            0f,
            Screen.height - 2f * margin - footerHeight);
        bool stackedHeader = Screen.width < UiLayout.MdMax;
        float galleryHeaderAllowance = stackedHeader ? 150f : 110f;
        float galleryHeight = Mathf.Max(
            80f,
            contentHeight - galleryHeaderAllowance);
        GUILayout.BeginArea(
            new Rect(margin, margin, contentWidth, contentHeight));
        GUILayout.BeginVertical(GUI.skin.box);
        if (stackedHeader)
        {
            GUILayout.Label(
                "Choose a portrait",
                CreationUiStyles.Title,
                GUILayout.ExpandWidth(true));
            GUILayout.BeginHorizontal();
            GUILayout.Label(
                "Search",
                CreationUiStyles.FieldLabel,
                GUILayout.Width(64f));
            portraitSearchText = GUILayout.TextField(
                portraitSearchText,
                CreationUiStyles.Input,
                GUILayout.ExpandWidth(true));
            GUILayout.EndHorizontal();
        }
        else
        {
            GUILayout.BeginHorizontal();
            GUILayout.Label(
                "Choose a portrait",
                CreationUiStyles.Title,
                GUILayout.Width(500f));
            GUILayout.Label(
                "Search",
                CreationUiStyles.FieldLabel,
                GUILayout.Width(80f));
            portraitSearchText = GUILayout.TextField(
                portraitSearchText,
                CreationUiStyles.Input,
                GUILayout.ExpandWidth(true));
            GUILayout.EndHorizontal();
        }

        List<PortraitGalleryEntry> entries = GetFilteredPortraitEntries();
        if (!string.IsNullOrEmpty(errorMessage))
        {
            GUILayout.Label(errorMessage, ErrorStyle());
        }
        DrawPortraitGallery(entries, galleryHeight, innerContentWidth);
        GUILayout.EndVertical();
        GUILayout.EndArea();

        GUILayout.BeginArea(new Rect(
            margin,
            Screen.height - margin - footerHeight,
            contentWidth,
            footerHeight));
        GUILayout.BeginHorizontal();
        bool previousEnabled = GUI.enabled;
        GUI.enabled = previousEnabled && !requestInProgress;
        GUILayout.FlexibleSpace();
        if (CreationUiStyles.TertiaryButton(
            "Close",
            GUILayout.Width(120f)))
        {
            ClosePortraitPicker();
        }
        GUI.enabled = previousEnabled;
        GUILayout.EndHorizontal();
        GUILayout.EndArea();
    }

    private List<PortraitGalleryEntry> GetFilteredPortraitEntries()
    {
        var entries = new List<PortraitGalleryEntry>();
        string query = portraitSearchText.Trim();
        foreach (var pack in draft?.portrait_packs ?? new PortraitPackDto[0])
        {
            foreach (var portrait in pack.portraits ?? new PortraitOptionDto[0])
            {
                if (!MatchesPortraitSearch(pack, portrait, query))
                {
                    continue;
                }
                entries.Add(new PortraitGalleryEntry
                {
                    Pack = pack,
                    Portrait = portrait
                });
            }
        }
        foreach (var portrait in draft?.generated_portraits
            ?? new GeneratedPortraitDto[0])
        {
            if (!MatchesGeneratedPortraitSearch(portrait, query))
            {
                continue;
            }
            entries.Add(new PortraitGalleryEntry
            {
                Generated = portrait
            });
        }
        return entries;
    }

    private static bool MatchesGeneratedPortraitSearch(
        GeneratedPortraitDto portrait,
        string query)
    {
        if (portrait == null)
        {
            return false;
        }
        if (string.IsNullOrEmpty(query) ||
            ContainsShopSearchText(portrait.reference, query) ||
            ContainsShopSearchText(portrait.provenance?.description, query) ||
            ContainsShopSearchText(portrait.provenance?.source, query) ||
            ContainsShopSearchText(portrait.provenance?.workflow, query) ||
            ContainsShopSearchText(portrait.provenance?.image_model, query))
        {
            return true;
        }
        return false;
    }

    private static bool MatchesPortraitSearch(
        PortraitPackDto pack,
        PortraitOptionDto portrait,
        string query)
    {
        if (string.IsNullOrEmpty(query) ||
            ContainsShopSearchText(portrait.name, query) ||
            ContainsShopSearchText(portrait.description, query) ||
            ContainsShopSearchText(pack.name, query) ||
            ContainsShopSearchText(pack.kind, query))
        {
            return true;
        }
        foreach (string tag in portrait.tags ?? new string[0])
        {
            if (ContainsShopSearchText(tag, query))
            {
                return true;
            }
        }
        return false;
    }

    private void DrawPortraitGallery(
        List<PortraitGalleryEntry> entries,
        float height,
        float width)
    {
        int columns = PortraitGalleryColumns(width);
        float tileSize = Mathf.Min(
            180f,
            Mathf.Max(1f, (width - 48f) / columns));
        GUILayout.BeginVertical(
            GUI.skin.box,
            GUILayout.Width(width),
            GUILayout.Height(height));
        float scrollHeight = Mathf.Max(60f, height - 42f);
        portraitGalleryScrollPosition = GUILayout.BeginScrollView(
            portraitGalleryScrollPosition,
            false,
            true,
            GUILayout.Height(scrollHeight));
        if (entries.Count == 0)
        {
            GUILayout.Label(
                "No portraits match this search.",
                CreationUiStyles.Body);
        }
        else
        {
            var bundledEntries = new List<PortraitGalleryEntry>();
            var generatedEntries = new List<PortraitGalleryEntry>();
            foreach (var entry in entries)
            {
                (entry.Generated != null ? generatedEntries : bundledEntries).Add(entry);
            }
            DrawPortraitGallerySection(
                "Portrait gallery",
                bundledEntries,
                columns,
                tileSize);
            DrawPortraitGallerySection(
                "Generated portraits",
                generatedEntries,
                columns,
                tileSize);
        }
        GUILayout.EndScrollView();
        GUILayout.EndVertical();
    }

    private void DrawPortraitGallerySection(
        string title,
        List<PortraitGalleryEntry> entries,
        int columns,
        float tileSize)
    {
        if (entries.Count == 0)
        {
            return;
        }
        GUILayout.Label(title, CreationUiStyles.Section);
        for (int index = 0; index < entries.Count; index += columns)
        {
            GUILayout.BeginHorizontal();
            for (int column = 0; column < columns; column++)
            {
                int entryIndex = index + column;
                if (entryIndex >= entries.Count)
                {
                    GUILayout.FlexibleSpace();
                    continue;
                }
                DrawPortraitTile(entries[entryIndex], tileSize);
            }
            GUILayout.EndHorizontal();
        }
    }

    private static int PortraitGalleryColumns(float width)
    {
        const float minimumTileWidth = 144f;
        float availableWidth = Mathf.Max(minimumTileWidth, width - 48f);
        return Mathf.Clamp(
            Mathf.FloorToInt(availableWidth / minimumTileWidth),
            1,
            10);
    }

    private void DrawPortraitTile(PortraitGalleryEntry entry, float tileSize)
    {
        string reference = entry.Generated != null
            ? entry.Generated.reference
            : entry.Portrait.asset_reference;
        bool isSelected = reference == portraitSelectionReference ||
            reference == CurrentPortraitReference(portraitFieldId);
        GUIContent content;
        if (entry.Generated != null)
        {
            content = new GUIContent(
                LoadGeneratedPortraitTexture(entry.Generated),
                GeneratedPortraitTooltip(entry.Generated));
        }
        else
        {
            content = new GUIContent(
                LoadPortraitTexture(entry.Portrait),
                entry.Portrait.name);
        }
        bool previousEnabled = GUI.enabled;
        GUI.enabled = previousEnabled && !requestInProgress;
        if (GUILayout.Button(
            content,
            isSelected ? CreationUiStyles.Primary : CreationUiStyles.Selection,
            GUILayout.Width(tileSize),
            GUILayout.Height(tileSize)))
        {
            portraitSelectionReference = reference;
            StartCoroutine(ApplySelectedPortrait());
        }
        GUI.enabled = previousEnabled;
    }

    private Texture2D LoadGeneratedPortraitTexture(GeneratedPortraitDto portrait)
    {
        if (portrait == null || string.IsNullOrEmpty(portrait.reference))
        {
            return GetFallbackPortraitTexture();
        }
        if (generatedPortraitTextures.TryGetValue(
            portrait.reference,
            out var texture) &&
            texture != null)
        {
            return texture;
        }
        if (appliedGeneratedPortraitReference == portrait.reference &&
            appliedGeneratedPortraitTexture != null)
        {
            return appliedGeneratedPortraitTexture;
        }
        if (!string.IsNullOrEmpty(portrait.image_url))
        {
            string url = apiBaseUrl + portrait.image_url;
            if (!failedGeneratedPortraitUrls.Contains(url))
            {
                StartCoroutine(LoadGeneratedPortraitImage(
                    portrait.image_url,
                    portrait.reference,
                    GeneratedPortraitImageTarget.Library));
            }
        }
        return GetFallbackPortraitTexture();
    }

    private static string GeneratedPortraitTooltip(GeneratedPortraitDto portrait)
    {
        var provenance = portrait != null ? portrait.provenance : null;
        if (provenance == null)
        {
            return "Generated portrait";
        }
        string description = string.IsNullOrEmpty(provenance.description)
            ? ""
            : provenance.description;
        string source = string.IsNullOrEmpty(provenance.source)
            ? ""
            : "\nSource: " + provenance.source;
        string terms = string.IsNullOrEmpty(provenance.source_terms)
            ? ""
            : "\nUsage terms: " + provenance.source_terms;
        return "Generated portrait" + source + terms +
            (string.IsNullOrEmpty(description) ? "" : "\n" + description);
    }

    private static string WrapPortraitPath(string value)
    {
        return (value ?? "").Replace("/", "/\n").Replace("-", "-\n");
    }

    private PortraitGalleryEntry FindPortraitEntry(string assetReference)
    {
        if (string.IsNullOrEmpty(assetReference))
        {
            return null;
        }
        foreach (var pack in draft?.portrait_packs ?? new PortraitPackDto[0])
        {
            foreach (var portrait in pack.portraits ?? new PortraitOptionDto[0])
            {
                if (portrait.asset_reference == assetReference)
                {
                    return new PortraitGalleryEntry
                    {
                        Pack = pack,
                        Portrait = portrait
                    };
                }
            }
        }
        return null;
    }

    private Texture2D LoadPortraitTexture(PortraitOptionDto portrait)
    {
        if (portrait != null && !string.IsNullOrEmpty(portrait.resource_path))
        {
            Texture2D texture = Resources.Load<Texture2D>(
                ResourcePath(portrait.resource_path));
            if (texture != null)
            {
                return texture;
            }
            ReportMissingPortraitReference(
                portrait.asset_reference,
                "bundled image resource '" + portrait.resource_path + "' is unavailable");
        }
        return GetFallbackPortraitTexture();
    }

    private void ReportMissingPortraitReference(string reference, string reason)
    {
        string key = string.IsNullOrEmpty(reference) ? "(empty)" : reference;
        if (reportedMissingPortraitReferences.Add(key))
        {
            Debug.LogWarning(
                "Portrait unavailable for '" + key + "': " + reason +
                "; using a fallback portrait.");
        }
    }

    private Texture2D GetFallbackPortraitTexture()
    {
        if (fallbackPortraitTexture == null)
        {
            const int width = 96;
            const int height = 120;
            fallbackPortraitTexture = new Texture2D(width, height);
            var pixels = new Color[width * height];
            Color background = new Color(0.17f, 0.17f, 0.22f, 1f);
            Color border = new Color(0.65f, 0.54f, 0.34f, 1f);
            Color face = new Color(0.72f, 0.62f, 0.54f, 1f);
            Color silhouette = new Color(0.29f, 0.29f, 0.34f, 1f);
            for (int y = 0; y < height; y++)
            {
                for (int x = 0; x < width; x++)
                {
                    int dx = x - width / 2;
                    int dy = y - 70;
                    bool head = dx * dx * 22 + dy * dy * 16 < 28 * 28 * 16;
                    bool shoulders = y < 44 && Mathf.Abs(dx) < 18 + (44 - y);
                    bool hair = head && y > 77;
                    bool isBorder = x < 3 || x >= width - 3 || y < 3 || y >= height - 3;
                    Color color = isBorder
                        ? border
                        : shoulders || hair
                            ? silhouette
                            : head
                                ? face
                                : background;
                    pixels[y * width + x] = color;
                }
            }
            fallbackPortraitTexture.SetPixels(pixels);
            fallbackPortraitTexture.Apply();
        }
        return fallbackPortraitTexture;
    }

    private void ClosePortraitPicker()
    {
        portraitPickerOpen = false;
        portraitSelectionReference = "";
        portraitSearchText = "";
    }

    private IEnumerator ApplySelectedPortrait()
    {
        if (FindPortraitEntry(portraitSelectionReference) == null)
        {
            errorMessage = "Select an available portrait before applying.";
            yield break;
        }
        errorMessage = "";
        var request = new StringFieldRequestDto
        {
            field_id = portraitFieldId,
            value = portraitSelectionReference
        };
        yield return UpdateField(JsonUtility.ToJson(request));
        if (string.IsNullOrEmpty(errorMessage))
        {
            textValues[portraitFieldId] = portraitSelectionReference;
            ClosePortraitPicker();
        }
    }

    private IEnumerator GeneratePortrait(string fieldId)
    {
        errorMessage = "";
        int stepIndex = FindStepIndex(draft.current_step);
        if (stepIndex < 0)
        {
            errorMessage = "The current appearance step is unavailable.";
            portraitGenerationState = PortraitGenerationState.Composer;
            yield break;
        }
        portraitFieldId = fieldId;
        if (portraitGenerationDescription.Length > 1000)
        {
            errorMessage = "Portrait description must contain at most 1000 characters.";
            portraitGenerationState = PortraitGenerationState.Composer;
            yield break;
        }

        savingAppearanceForPortrait = true;
        yield return SaveCurrentStepFields(stepIndex);
        savingAppearanceForPortrait = false;
        if (!string.IsNullOrEmpty(errorMessage))
        {
            portraitGenerationState = PortraitGenerationState.Composer;
            yield break;
        }

        var request = new GeneratePortraitRequestDto
        {
            description = portraitGenerationDescription
        };
        generatingPortrait = true;
        yield return SendRequest(
            "POST",
            "/api/drafts/" + Uri.EscapeDataString(draftId) + "/portrait-candidates",
            JsonUtility.ToJson(request),
            (status, response) =>
            {
                if (status == 201 || IsSuccess(status))
                {
                    var updated = JsonUtility.FromJson<DraftResponseDto>(response);
                    ApplyDraft(updated, true);
                    generatingPortrait = false;
                    if (updated?.portrait_generation != null &&
                        NormalizeCandidate(updated.portrait_generation.candidate) != null)
                    {
                        portraitGenerationState = PortraitGenerationState.CandidatePreview;
                    }
                    else
                    {
                        errorMessage = "The service did not return a portrait candidate.";
                        portraitGenerationState = PortraitGenerationState.Composer;
                    }
                }
                else
                {
                    generatingPortrait = false;
                    SetError(response);
                    portraitGenerationState = PortraitGenerationState.Composer;
                }
            });
    }

    private IEnumerator UsePortraitCandidate(string candidateId, string fieldId)
    {
        yield return SendRequest(
            "POST",
            "/api/drafts/" + Uri.EscapeDataString(draftId) +
                "/portrait-candidates/" + Uri.EscapeDataString(candidateId) + "/apply",
            "{}",
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }
                var updated = JsonUtility.FromJson<DraftResponseDto>(response);
                ApplyDraft(updated, true);
                if (serverFieldValues.TryGetValue(fieldId, out var fieldValue))
                {
                    textValues[fieldId] = fieldValue.text_value ?? "";
                }
                portraitGenerationState = PortraitGenerationState.Closed;
                errorMessage = "";
            });
    }

    private IEnumerator DiscardPortraitCandidate(string candidateId)
    {
        yield return SendRequest(
            "POST",
            "/api/drafts/" + Uri.EscapeDataString(draftId) +
                "/portrait-candidates/" + Uri.EscapeDataString(candidateId) + "/discard",
            "{}",
            (status, response) =>
            {
                if (IsSuccess(status))
                {
                    ApplyDraft(JsonUtility.FromJson<DraftResponseDto>(response), true);
                    portraitGenerationState = PortraitGenerationState.Closed;
                    errorMessage = "";
                }
                else
                {
                    SetError(response);
                }
            });
    }

    private IEnumerator LoadGeneratedPortraitImage(
        string imagePath,
        string reference,
        GeneratedPortraitImageTarget target)
    {
        string url = apiBaseUrl + imagePath;
        if (!loadingGeneratedPortraitUrls.Add(url))
        {
            yield break;
        }
        using (UnityWebRequest request = UnityWebRequest.Get(url))
        {
            yield return request.SendWebRequest();
            if (request.result != UnityWebRequest.Result.Success)
            {
                failedGeneratedPortraitUrls.Add(url);
                SetError("Could not load generated portrait image: " + request.error);
            }
            else if (string.IsNullOrEmpty(request.GetResponseHeader("Content-Type")) ||
                !request.GetResponseHeader("Content-Type").StartsWith(
                "image/",
                StringComparison.OrdinalIgnoreCase))
            {
                failedGeneratedPortraitUrls.Add(url);
                SetError("The character service returned a non-image portrait response.");
            }
            else
            {
                var texture = new Texture2D(2, 2, TextureFormat.RGBA32, false);
                if (!ImageConversion.LoadImage(texture, request.downloadHandler.data, false))
                {
                    Destroy(texture);
                    failedGeneratedPortraitUrls.Add(url);
                    SetError("The generated portrait response could not be decoded.");
                }
                else if (target == GeneratedPortraitImageTarget.Applied &&
                    appliedGeneratedPortraitReference == reference)
                {
                    if (appliedGeneratedPortraitTexture != null)
                    {
                        Destroy(appliedGeneratedPortraitTexture);
                    }
                    appliedGeneratedPortraitTexture = texture;
                }
                else if (target == GeneratedPortraitImageTarget.Candidate &&
                    candidatePortraitId == reference)
                {
                    if (candidatePortraitTexture != null)
                    {
                        Destroy(candidatePortraitTexture);
                    }
                    candidatePortraitTexture = texture;
                }
                else if (target == GeneratedPortraitImageTarget.Library)
                {
                    if (generatedPortraitTextures.TryGetValue(
                        reference,
                        out var previousTexture) &&
                        previousTexture != null)
                    {
                        Destroy(previousTexture);
                    }
                    generatedPortraitTextures[reference] = texture;
                }
                else
                {
                    Destroy(texture);
                }
            }
        }
        loadingGeneratedPortraitUrls.Remove(url);
    }

    private void DrawSkillRanks(CreationFieldDto field)
    {
        var fieldValue = serverFieldValues.ContainsKey(field.id)
            ? serverFieldValues[field.id]
            : null;
        var allocation = fieldValue?.skill_allocation;
        if (allocation == null)
        {
            GUILayout.Label("Choose a class and set Intelligence to calculate skill points.");
            return;
        }

        if (allocation.options == null)
        {
            return;
        }

        float spentPoints = 0f;
        foreach (var option in allocation.options)
        {
            if (string.IsNullOrEmpty(option.skill_id))
            {
                continue;
            }
            float ranks = skillRankValues.TryGetValue(option.skill_id, out var value)
                ? value
                : option.ranks;
            spentPoints += ranks * option.cost_per_rank;
        }
        float remainingPoints = Mathf.Max(0f, allocation.available_points - spentPoints);
        GUILayout.Label(
            "Level 1 " + allocation.class_name + " skill points: " +
            spentPoints.ToString("0.##",
                System.Globalization.CultureInfo.InvariantCulture) + " spent / " +
            allocation.available_points + " available (" +
            remainingPoints.ToString("0.##",
                System.Globalization.CultureInfo.InvariantCulture) + " remaining)");

        foreach (var option in allocation.options)
        {
            if (string.IsNullOrEmpty(option.skill_id))
            {
                continue;
            }

            float current = skillRankValues.TryGetValue(option.skill_id, out var value)
                ? value
                : option.ranks;
            float rankStep = option.cost_per_rank == 1 ? 1f : 0.5f;
            float pointCost = rankStep * option.cost_per_rank;
            bool sideBySide = UiLayout.CurrentDensity.SideBySide;
            if (sideBySide)
            {
                GUILayout.BeginHorizontal(GUI.skin.box);
                GUILayout.Label(
                    option.label + " — " + option.detail +
                    (option.is_class_skill ? " · class skill" : " · cross-class"),
                    CreationUiStyles.Body,
                    GUILayout.MinWidth(320));
            }
            else
            {
                GUILayout.BeginVertical(GUI.skin.box);
                GUILayout.Label(option.label, CreationUiStyles.FieldLabel);
                GUILayout.Label(
                    (option.detail ?? "") +
                    (option.is_class_skill ? " · class skill" : " · cross-class"),
                    CreationUiStyles.Caption);
                GUILayout.BeginHorizontal();
            }
            bool previousEnabled = GUI.enabled;
            GUI.enabled = previousEnabled && current >= rankStep;
            if (CreationUiStyles.IconButton(new GUIContent("-"), GUILayout.Width(40)))
            {
                current = Mathf.Max(0f, current - rankStep);
                skillRankValues[option.skill_id] = current;
                spentPoints = Mathf.Max(0f, spentPoints - pointCost);
                remainingPoints = Mathf.Min(
                    allocation.available_points,
                    remainingPoints + pointCost);
            }
            GUI.enabled = previousEnabled;
            GUILayout.Label(current.ToString(
                "0.##",
                System.Globalization.CultureInfo.InvariantCulture) +
                " ranks");
            GUI.enabled = previousEnabled &&
                current + rankStep <= option.maximum_ranks &&
                pointCost <= remainingPoints;
            if (CreationUiStyles.IconButton(new GUIContent("+"), GUILayout.Width(40)))
            {
                current += rankStep;
                skillRankValues[option.skill_id] = current;
                spentPoints += pointCost;
                remainingPoints = Mathf.Max(0f, remainingPoints - pointCost);
            }
            GUI.enabled = previousEnabled;
            GUILayout.Label(
                option.maximum_ranks.ToString(
                    "0.##",
                    System.Globalization.CultureInfo.InvariantCulture) + " max");
            GUILayout.EndHorizontal();
            if (!sideBySide)
            {
                GUILayout.EndVertical();
            }
        }
    }

    private bool HasNestedOptions(CreationFieldDto field)
    {
        foreach (var option in field.options ?? new CreationOptionDto[0])
        {
            if (!string.IsNullOrEmpty(option.parent_id))
            {
                return true;
            }
        }
        return false;
    }

    private void DrawNestedChoices(CreationFieldDto field)
    {
        var options = field.options ?? new CreationOptionDto[0];
        var selected = GetSelectedValues(field.id);
        foreach (var parent in options)
        {
            if (!string.IsNullOrEmpty(parent.parent_id))
            {
                continue;
            }

            var children = new List<CreationOptionDto>();
            foreach (var option in options)
            {
                if (option.parent_id == parent.id)
                {
                    children.Add(option);
                }
            }
            if (children.Count == 0)
            {
                DrawChoiceOption(field, parent, parent.label);
                continue;
            }

            bool expanded = expandedChoiceFields.Contains(field.id + ":" + parent.id);
            bool isParentSelected = selected.Contains(parent.id);
            bool isChildSelected = false;
            string selectedChildLabel = "";
            foreach (var child in children)
            {
                if (selected.Contains(child.id))
                {
                    isChildSelected = true;
                    selectedChildLabel = child.label;
                    break;
                }
            }

            string displayLabel = parent.label;
            if (isChildSelected)
            {
                displayLabel += " (" + selectedChildLabel + ")  [Selected]";
            }
            else if (isParentSelected)
            {
                displayLabel += " (Standard)  [Selected]";
            }

            string key = field.id + ":" + parent.id;
            bool isCurrentSelected = isParentSelected || isChildSelected;

            GUILayout.BeginHorizontal();
            if (GUILayout.Toggle(
                isCurrentSelected,
                displayLabel,
                CreationUiStyles.Selection,
                GUILayout.ExpandWidth(true)))
            {
                if (!isCurrentSelected)
                {
                    if (!field.multiple)
                    {
                        selected.Clear();
                    }
                    selected.Add(parent.id);
                    expandedChoiceFields.Add(key);
                }
            }
            else if (isCurrentSelected && !field.required)
            {
                selected.Remove(parent.id);
                foreach (var child in children)
                {
                    selected.Remove(child.id);
                }
            }

            string arrow = expanded ? " ▲ " : " ▼ ";
            if (CreationUiStyles.IconButton(
                new GUIContent(arrow),
                GUILayout.Width(44)))
            {
                if (expanded)
                {
                    expandedChoiceFields.Remove(key);
                }
                else
                {
                    expandedChoiceFields.Add(key);
                }
            }
            GUILayout.EndHorizontal();

            if (!expanded)
            {
                continue;
            }

            DrawChoiceOption(field, parent, "    " + parent.label + " (Standard)");
            foreach (var child in children)
            {
                DrawChoiceOption(field, child, "    " + child.label);
            }
        }
    }

    private void DrawChoiceOption(
        CreationFieldDto field,
        CreationOptionDto option,
        string label)
    {
        var selected = GetSelectedValues(field.id);
        bool isSelected = selected.Contains(option.id);
        string displayLabel = label + (isSelected ? "  [Selected]" : "");
        bool next = GUILayout.Toggle(
            isSelected,
            displayLabel,
            CreationUiStyles.Selection);
        if (next)
        {
            if (!field.multiple)
            {
                selected.Clear();
            }
            else if (!isSelected &&
                field.max_selections > 0 &&
                selected.Count >= field.max_selections)
            {
                return;
            }
            selected.Add(option.id);
        }
        else if (field.multiple)
        {
            selected.Remove(option.id);
        }
        else if (isSelected && !field.required)
        {
            selected.Remove(option.id);
        }
    }

    private bool IsIndividuallyRollable(CreationFieldDto field)
    {
        if (field.roll == null)
        {
            return false;
        }
        foreach (var group in flow.creation_flow.score_groups
            ?? new CreationScoreGroupDto[0])
        {
            foreach (var member in group.field_ids ?? new string[0])
            {
                if (member == field.id)
                {
                    return true;
                }
            }
        }
        return false;
    }

    private HashSet<string> GetSelectedValues(string fieldId)
    {
        if (!selectedValues.TryGetValue(fieldId, out var values))
        {
            values = new HashSet<string>();
            selectedValues[fieldId] = values;
        }
        return values;
    }

    private IEnumerator SaveStepAndContinue(int stepIndex)
    {
        yield return SaveCurrentStepFields(stepIndex);
        if (!string.IsNullOrEmpty(errorMessage))
        {
            yield break;
        }

        if (stepIndex + 1 < flow.creation_flow.steps.Length)
        {
            yield return SendRequest(
                "POST",
                "/api/drafts/" + Uri.EscapeDataString(draftId) + "/advance",
                "{}",
                (status, response) =>
                {
                    if (IsSuccess(status))
                    {
                        ApplyDraft(JsonUtility.FromJson<DraftResponseDto>(response), true);
                    }
                    else
                    {
                        SetError(response);
                    }
                });
        }
        else
        {
            yield return LoadReview();
        }
    }

    private IEnumerator SaveStepAndNavigate(int currentStepIndex, int targetStepIndex)
    {
        yield return SaveCurrentStepFields(currentStepIndex);
        if (!string.IsNullOrEmpty(errorMessage))
        {
            yield break;
        }

        var request = new StepSelectionRequestDto
        {
            step_id = flow.creation_flow.steps[targetStepIndex].id
        };
        yield return SendRequest(
            "POST",
            "/api/drafts/" + Uri.EscapeDataString(draftId) + "/step",
            JsonUtility.ToJson(request),
            (status, response) =>
            {
                if (IsSuccess(status))
                {
                    ApplyDraft(JsonUtility.FromJson<DraftResponseDto>(response), true);
                }
                else
                {
                    SetError(response);
                }
            });
    }

    private IEnumerator SaveCurrentStepFields(int stepIndex)
    {
        var step = flow.creation_flow.steps[stepIndex];
        foreach (var field in step.fields)
        {
            if (field.type == "choice")
            {
                if ((field.definition_type == "item" || field.category == "equipment") &&
                    draft != null && draft.equipment_shop != null)
                {
                    continue;
                }
                if (field.skill_selection == "ranks")
                {
                    var ranks = new List<SkillRankEntryDto>();
                    foreach (var option in field.options ?? new CreationOptionDto[0])
                    {
                        float value = skillRankValues.ContainsKey(option.id)
                            ? skillRankValues[option.id]
                            : 0f;
                        if (value > 0f)
                        {
                            ranks.Add(new SkillRankEntryDto
                            {
                                skill_id = option.id,
                                ranks = value
                            });
                        }
                    }
                    var request = new SkillRanksFieldRequestDto
                    {
                        field_id = field.id,
                        value = ranks.ToArray()
                    };
                    yield return UpdateField(JsonUtility.ToJson(request));
                    if (!string.IsNullOrEmpty(errorMessage))
                    {
                        yield break;
                    }
                    continue;
                }
                string[] choices = new List<string>(GetSelectedValues(field.id)).ToArray();
                if (field.required && choices.Length == 0)
                {
                    errorMessage = field.label + " is required.";
                    yield break;
                }
                if (field.multiple)
                {
                    var request = new MultipleChoiceFieldRequestDto
                    {
                        field_id = field.id,
                        value = choices
                    };
                    yield return UpdateField(JsonUtility.ToJson(request));
                }
                else
                {
                    var request = new StringFieldRequestDto
                    {
                        field_id = field.id,
                        value = choices.Length > 0 ? choices[0] : null
                    };
                    yield return UpdateField(JsonUtility.ToJson(request));
                }
            }
            else if (field.type == "presentation" &&
                field.slot == "gender_presentation")
            {
                string value = textValues.ContainsKey(field.id)
                    ? textValues[field.id]
                    : "";
                if (string.IsNullOrEmpty(value) && IsFieldRequired(field))
                {
                    errorMessage = field.label + " is required.";
                    yield break;
                }
                var request = new StringFieldRequestDto
                {
                    field_id = field.id,
                    value = string.IsNullOrEmpty(value) ? null : value
                };
                yield return UpdateField(JsonUtility.ToJson(request));
            }
            else if (field.type == "presentation" && field.slot == "portrait")
            {
                continue;
            }
            else if (field.type == "number" ||
                (field.type == "presentation" && field.slot == "scale"))
            {
                string raw = textValues.ContainsKey(field.id) ? textValues[field.id] : "";
                if (field.type == "presentation")
                {
                    if (float.TryParse(
                        raw,
                        System.Globalization.NumberStyles.Float,
                        System.Globalization.CultureInfo.InvariantCulture,
                        out float number))
                    {
                        yield return UpdateField(JsonUtility.ToJson(
                            new FloatFieldRequestDto { field_id = field.id, value = number }));
                    }
                    else
                    {
                        errorMessage = field.label + " must be a valid number.";
                        yield break;
                    }
                }
                else if (int.TryParse(raw, out int number))
                {
                    yield return UpdateField(JsonUtility.ToJson(
                        new IntegerFieldRequestDto { field_id = field.id, value = number }));
                }
                else
                {
                    errorMessage = field.label + " must be a whole number.";
                    yield break;
                }
            }
            else
            {
                string raw = textValues.ContainsKey(field.id) ? textValues[field.id] : "";
                var request = new StringFieldRequestDto
                {
                    field_id = field.id,
                    value = raw
                };
                yield return UpdateField(JsonUtility.ToJson(request));
            }
            if (!string.IsNullOrEmpty(errorMessage))
            {
                yield break;
            }
        }
    }

    private IEnumerator SaveStepAndExit(int stepIndex)
    {
        yield return SaveCurrentStepFields(stepIndex);
        if (string.IsNullOrEmpty(errorMessage))
        {
            screen = ClientScreen.Rulesets;
        }
    }

    private IEnumerator UpdateField(string json)
    {
        yield return SendRequest(
            "PUT",
            "/api/drafts/" + Uri.EscapeDataString(draftId),
            json,
            (status, response) =>
            {
                if (IsSuccess(status))
                {
                    ApplyDraft(JsonUtility.FromJson<DraftResponseDto>(response), true);
                }
                else
                {
                    SetError(response);
                }
            });
    }

    private IEnumerator RollField(string fieldId)
    {
        var request = new RollFieldRequestDto { field_id = fieldId };
        yield return SendRequest(
            "POST",
            "/api/drafts/" + Uri.EscapeDataString(draftId) + "/roll",
            JsonUtility.ToJson(request),
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }

                var updated = JsonUtility.FromJson<DraftResponseDto>(response);
                ApplyDraft(updated, true);
                if (serverFieldValues.TryGetValue(fieldId, out var fieldValue))
                {
                    textValues[fieldId] = fieldValue.number_value.ToString(
                        System.Globalization.CultureInfo.InvariantCulture);
                }
            });
    }

    private IEnumerator RollGroup(string groupId)
    {
        var request = new RollGroupRequestDto { group_id = groupId };
        yield return SendRequest(
            "POST",
            "/api/drafts/" + Uri.EscapeDataString(draftId) + "/roll-group",
            JsonUtility.ToJson(request),
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }

                var updated = JsonUtility.FromJson<DraftResponseDto>(response);
                ApplyDraft(updated, true);
                foreach (var fieldValue in serverFieldValues.Values)
                {
                    if (fieldValue.is_number &&
                        fieldValue.roll_count > 0 &&
                        IsInScoreGroup(groupId, fieldValue.field_id))
                    {
                        textValues[fieldValue.field_id] =
                            fieldValue.number_value.ToString(
                                System.Globalization.CultureInfo.InvariantCulture);
                    }
                }
            });
    }

    private bool IsInScoreGroup(string groupId, string fieldId)
    {
        foreach (var group in flow.creation_flow.score_groups
            ?? new CreationScoreGroupDto[0])
        {
            if (group.id != groupId)
            {
                continue;
            }
            foreach (var member in group.field_ids ?? new string[0])
            {
                if (member == fieldId)
                {
                    return true;
                }
            }
        }
        return false;
    }

    private static string JoinValues(int[] values)
    {
        if (values == null || values.Length == 0)
        {
            return "none";
        }
        return string.Join(", ", Array.ConvertAll(values, value => value.ToString()));
    }

    private static string FormatDroppedDice(int[] values)
    {
        return values == null || values.Length == 0
            ? ""
            : " (dropped " + JoinValues(values) + ")";
    }

    private IEnumerator LoadReview()
    {
        yield return SendRequest(
            "POST",
            "/api/drafts/" + Uri.EscapeDataString(draftId) + "/review",
            "{}",
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }
                draft.review = JsonUtility.FromJson<ReviewDto>(response);
                screen = ClientScreen.Review;
            });
    }

    private void DrawReview()
    {
        GUILayout.Label("Character review", CreationUiStyles.Title);
        GUILayout.Label(characterName + " - " + selectedRuleset.name, CreationUiStyles.Body);
        if (draft.review != null)
        {
            foreach (var issue in draft.review.issues ?? new ValidationIssueDto[0])
            {
                GUILayout.Label(
                    issue.severity.ToUpperInvariant() + ": " + issue.message,
                    issue.severity == "error" ? ErrorStyle() : CreationUiStyles.Body);
            }
            if (draft.review.can_finalize &&
                CreationUiStyles.PrimaryButton(
                    CreationIcons.ActionContent(CreationIcons.Save, "Save character")))
            {
                StartCoroutine(FinalizeCharacter());
            }
            else if (!draft.review.can_finalize)
            {
                GUILayout.Label("Resolve blocking issues before saving.", CreationUiStyles.Body);
            }
        }
        if (CreationUiStyles.TertiaryButton("Return to creation"))
        {
            screen = ClientScreen.Editing;
        }
    }

    private IEnumerator FinalizeCharacter()
    {
        characterId = "";
        assembledParty = null;
        yield return SendRequest(
            "POST",
            "/api/drafts/" + Uri.EscapeDataString(draftId) + "/finalize",
            "{}",
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }
                characterId = JsonUtility.FromJson<FinalizedCharacterDto>(response)
                    .character.id;
            });
        if (string.IsNullOrEmpty(characterId))
        {
            yield break;
        }
        if (selectedAdventure != null)
        {
            yield return AssembleAdventureParty();
            if (assembledParty == null)
            {
                yield break;
            }
            screen = ClientScreen.Party;
            yield break;
        }
        yield return StartBoardSession();
    }

    private IEnumerator StartBoardSession()
    {
        yield return SendRequest(
            "POST",
            "/api/characters/" + Uri.EscapeDataString(characterId) + "/start",
            "{}",
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }

                var envelope = JsonUtility.FromJson<SessionEnvelopeDto>(response);
                RestoreJourneyView();
                activeTheme = envelope.theme;
                tacticalProjection?.Render(envelope);
                immersiveProjection?.Render(envelope);
                screen = ClientScreen.Board;
            });
    }

    private IEnumerator StartJourneySession()
    {
        if (selectedAdventure == null || assembledParty == null)
        {
            SetError("Choose a journey and assemble its party first.");
            yield break;
        }
        string path = "/api/rulesets/" + Uri.EscapeDataString(selectedRuleset.id) +
            "/adventures/" + Uri.EscapeDataString(selectedAdventure.id) + "/start";
        yield return SendRequest("POST", path,
            JsonUtility.ToJson(new AdventurePartyRequestDto { character_id = characterId }),
            (status, response) => ApplyJourneyResponse(status, response));
    }

    private void ApplyJourneyResponse(long status, string response)
    {
        if (!IsSuccess(status))
        {
            SetError(response);
            return;
        }
        SessionEnvelopeDto envelope = JsonUtility.FromJson<SessionEnvelopeDto>(response);
        if (envelope == null || envelope.snapshot == null || envelope.snapshot.entities == null ||
            envelope.snapshot.entities.Length == 0 || envelope.snapshot.tilemap == null)
        {
            SetError("The service returned an invalid journey session.");
            return;
        }
        journeyEnvelope = envelope;
        activeTheme = envelope.theme;
        tacticalProjection?.Render(envelope);
        immersiveProjection?.Render(envelope);
        ConfigureJourneyView();
        screen = ClientScreen.Board;
    }

    private void ConfigureJourneyView()
    {
        if (tacticalProjection != null) tacticalProjection.gameObject.SetActive(!immersiveJourneyView);
        if (immersiveProjection != null) immersiveProjection.gameObject.SetActive(immersiveJourneyView);
        if (Camera.main == null || journeyEnvelope == null) return;
        PositionDto position = journeyEnvelope.snapshot.entities[0].position;
        if (position == null) return;
        Camera camera = Camera.main;
        if (!savedJourneyCamera)
        {
            previousCameraPosition = camera.transform.position;
            previousCameraRotation = camera.transform.rotation;
            previousCameraOrthographic = camera.orthographic;
            previousCameraSize = camera.orthographicSize;
            savedJourneyCamera = true;
        }
        camera.orthographic = !immersiveJourneyView;
        camera.orthographicSize = 9f;
        camera.transform.position = immersiveJourneyView
            ? new Vector3(position.x, 10f, position.y - 8f)
            : new Vector3(position.x, 18f, position.y);
        camera.transform.rotation = immersiveJourneyView
            ? Quaternion.Euler(50f, 0f, 0f) : Quaternion.Euler(90f, 0f, 0f);
    }

    private void RestoreJourneyView()
    {
        journeyEnvelope = null;
        if (tacticalProjection != null) tacticalProjection.gameObject.SetActive(true);
        if (immersiveProjection != null) immersiveProjection.gameObject.SetActive(true);
        if (savedJourneyCamera && Camera.main != null)
        {
            Camera.main.transform.position = previousCameraPosition;
            Camera.main.transform.rotation = previousCameraRotation;
            Camera.main.orthographic = previousCameraOrthographic;
            Camera.main.orthographicSize = previousCameraSize;
        }
        savedJourneyCamera = false;
    }

    private IEnumerator JourneyAction(string action, string body)
    {
        string path = "/api/journey-sessions/" + Uri.EscapeDataString(journeyEnvelope.snapshot.session_id) + "/" + action;
        yield return SendRequest("POST", path, body, (status, response) => ApplyJourneyResponse(status, response));
    }

    private IEnumerator ChooseStartingWealth(string method)
    {
        var request = new StartingWealthRequestDto { method = method };
        yield return SendRequest(
            "POST",
            "/api/drafts/" + Uri.EscapeDataString(draftId) + "/equipment/wealth",
            JsonUtility.ToJson(request),
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }
                ApplyDraft(JsonUtility.FromJson<DraftResponseDto>(response), true);
            });
    }

    private IEnumerator PurchaseEquipmentItem(string itemId)
    {
        var request = new PurchaseEquipmentRequestDto { item_id = itemId };
        yield return SendRequest(
            "POST",
            "/api/drafts/" + Uri.EscapeDataString(draftId) + "/equipment/purchase",
            JsonUtility.ToJson(request),
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }
                ApplyDraft(JsonUtility.FromJson<DraftResponseDto>(response), true);
            });
    }

    private IEnumerator EquipEquipmentItem(string instanceId, string slot)
    {
        var request = new EquipItemRequestDto { instance_id = instanceId, slot = slot };
        yield return SendRequest(
            "POST",
            "/api/drafts/" + Uri.EscapeDataString(draftId) + "/equipment/equip",
            JsonUtility.ToJson(request),
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }
                ApplyDraft(JsonUtility.FromJson<DraftResponseDto>(response), true);
            });
    }

    private IEnumerator UnequipEquipmentItem(string instanceId)
    {
        var request = new UnequipItemRequestDto { instance_id = instanceId };
        yield return SendRequest(
            "POST",
            "/api/drafts/" + Uri.EscapeDataString(draftId) + "/equipment/unequip",
            JsonUtility.ToJson(request),
            (status, response) =>
            {
                if (!IsSuccess(status))
                {
                    SetError(response);
                    return;
                }
                ApplyDraft(JsonUtility.FromJson<DraftResponseDto>(response), true);
            });
    }

    private void DrawBoardStatus()
    {
        if (themeLogo != null)
        {
            GUILayout.Label(themeLogo, GUILayout.Width(64), GUILayout.Height(64));
        }
        GUILayout.Label("Local solo session");
        GUILayout.Label("Character: " + characterName);
        if (journeyEnvelope != null && journeyEnvelope.snapshot != null)
        {
            SessionSnapshotDto snapshot = journeyEnvelope.snapshot;
            PositionDto position = snapshot.entities[0].position;
            GUILayout.Label("Location: " + snapshot.location_id + "  Tile: " + position.x + ", " + position.y);
            if (GUILayout.Button(immersiveJourneyView ? "Switch to tactical view" : "Switch to immersive view"))
            {
                immersiveJourneyView = !immersiveJourneyView;
                ConfigureJourneyView();
            }
            GUILayout.BeginHorizontal();
            if (GUILayout.Button("North")) MoveJourney(0, -1, position);
            if (GUILayout.Button("South")) MoveJourney(0, 1, position);
            if (GUILayout.Button("West")) MoveJourney(-1, 0, position);
            if (GUILayout.Button("East")) MoveJourney(1, 0, position);
            GUILayout.EndHorizontal();
            MapLinkDto[] links = snapshot.transitions ?? new MapLinkDto[0];
            for (int i = 0; i < links.Length; i++)
            {
                MapLinkDto link = links[i];
                if (link != null && link.source != null &&
                    link.source.x == position.x && link.source.y == position.y &&
                    GUILayout.Button("Travel to " + link.destination_location))
                {
                    StartCoroutine(JourneyAction("transition",
                        JsonUtility.ToJson(new JourneyTransitionRequestDto { index = i })));
                }
            }
        }
        if (GUILayout.Button("Back to rulesets"))
        {
            RestoreJourneyView();
            screen = ClientScreen.Rulesets;
        }
    }

    private void MoveJourney(int dx, int dy, PositionDto position)
    {
        StartCoroutine(JourneyAction("move", JsonUtility.ToJson(new JourneyMoveRequestDto {
            position = new MapPointDto { x = position.x + dx, y = position.y + dy }
        })));
    }

    private IEnumerator SendRequest(
        string method,
        string path,
        string body,
        Action<long, string> completed)
    {
        if (requestInProgress)
        {
            yield break;
        }
        requestInProgress = true;
        errorMessage = "";
        string url = apiBaseUrl + path;
        using (var request = new UnityWebRequest(url, method))
        {
            request.downloadHandler = new DownloadHandlerBuffer();
            if (body != null)
            {
                request.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(body));
                request.SetRequestHeader("Content-Type", "application/json");
            }
            yield return request.SendWebRequest();
            long status = request.responseCode;
            string response = request.downloadHandler.text;
            requestInProgress = false;
            completed(status, response);
        }
    }

    private bool IsSuccess(long status)
    {
        return status >= 200 && status < 300;
    }

    private void SetError(string response)
    {
        errorMessage = response;
        Debug.LogWarning("Character service request failed: " + response);
    }

    private void ApplyThemeStyles()
    {
        if (defaultSkin == null)
        {
            defaultSkin = GUI.skin;
            themedSkin = Instantiate(defaultSkin);
        }
        if (themedSkin == null)
        {
            themedSkin = Instantiate(defaultSkin);
        }
        GUI.skin = themedSkin;
        Font interfaceFont = screen == ClientScreen.Board && themeFont != null
            ? themeFont
            : defaultSkin.font;
        GUI.skin.font = interfaceFont;
        GUI.skin.label.font = interfaceFont;
        GUI.skin.button.font = interfaceFont;
        GUI.skin.textField.font = interfaceFont;
        GUI.skin.textArea.font = interfaceFont;
        GUI.backgroundColor = Color.white;
        GUI.contentColor = Color.white;
        if (activeTheme == null || activeTheme.tokens == null)
        {
            return;
        }

        if (ColorUtility.TryParseHtmlString(activeTheme.tokens.primary, out var primary))
        {
            GUI.backgroundColor = primary;
        }
        if (ColorUtility.TryParseHtmlString(activeTheme.tokens.text, out var text))
        {
            GUI.contentColor = text;
            GUI.skin.label.normal.textColor = text;
            ApplyTextColor(GUI.skin.button, text);
            ApplyTextColor(GUI.skin.toggle, text);
            ApplyTextColor(GUI.skin.textField, text);
            ApplyTextColor(GUI.skin.textArea, text);
        }
        if (ColorUtility.TryParseHtmlString(activeTheme.tokens.accent, out var accent))
        {
            GUI.skin.button.active.textColor = accent;
            GUI.skin.button.onActive.textColor = accent;
            GUI.skin.toggle.active.textColor = accent;
            GUI.skin.toggle.onActive.textColor = accent;
        }
        if (themePanel != null)
        {
            ApplyStyleTexture(GUI.skin.box, themePanel, themePanel, themePanel);
            ApplyStyleTexture(GUI.skin.window, themePanel, themePanel, themePanel);
            GUI.skin.box.border = new RectOffset(12, 12, 12, 12);
            GUI.skin.window.border = new RectOffset(12, 12, 12, 12);
        }
        if (themeControl != null)
        {
            ApplyStyleTexture(
                GUI.skin.button,
                themeControl,
                themeControlHover,
                themeControlActive);
            ApplyStyleTexture(
                GUI.skin.toggle,
                themeControl,
                themeControlHover,
                themeControlActive);
            GUI.skin.button.border = new RectOffset(8, 8, 8, 8);
            GUI.skin.toggle.border = new RectOffset(8, 8, 8, 8);
            GUI.skin.textField.border = new RectOffset(8, 8, 8, 8);
            GUI.skin.textArea.border = new RectOffset(8, 8, 8, 8);
            ApplyStyleTexture(
                GUI.skin.textField,
                themeControl,
                themeControlHover,
                themeControlActive);
            ApplyStyleTexture(
                GUI.skin.textArea,
                themeControl,
                themeControlHover,
                themeControlActive);
        }
    }

    private void LoadThemeAssets()
    {
        if (defaultSkin == null)
        {
            defaultSkin = GUI.skin;
        }
        string key = activeTheme?.tokens?.background ?? "";
        key += "|" + activeTheme?.tokens?.surface;
        key += "|" + activeTheme?.tokens?.primary;
        key += "|" + activeTheme?.tokens?.secondary;
        key += "|" + activeTheme?.tokens?.accent;
        key += "|" + activeTheme?.tokens?.text;
        foreach (var asset in activeTheme?.assets ?? new ThemeAssetDto[0])
        {
            key += "|" + asset.slot + ":" + asset.asset;
        }
        if (key == loadedThemeKey)
        {
            return;
        }
        loadedThemeKey = key;
        themeLogo = null;
        themeFont = null;
        themeBackground = null;
        themePanel = null;
        themeControl = null;
        themeControlHover = null;
        themeControlActive = null;
        themeMetalTrim = null;
        themeBoardFrame = null;
        themedSkin = Instantiate(defaultSkin);
        boardFrameStyle = null;
        foreach (var diagnostic in activeTheme?.diagnostics ?? new ThemeDiagnosticDto[0])
        {
            Debug.LogWarning(
                "Theme asset unavailable for slot '" + diagnostic.slot +
                "' (" + diagnostic.asset + "); using the default UI style.");
        }
        foreach (var asset in activeTheme?.assets ?? new ThemeAssetDto[0])
        {
            if (string.IsNullOrEmpty(asset.asset))
            {
                continue;
            }
            if (asset.slot == "logo")
            {
                themeLogo = Resources.Load<Texture2D>(ResourcePath(asset.asset));
            }
            else if (asset.slot == "display_font")
            {
                themeFont = Resources.Load<Font>(ResourcePath(asset.asset));
            }
            else if (asset.slot == "ui_background")
            {
                themeBackground = LoadThemeTexture(asset);
            }
            else if (asset.slot == "ui_panel")
            {
                themePanel = LoadThemeTexture(asset);
            }
            else if (asset.slot == "ui_control")
            {
                themeControl = LoadThemeTexture(asset);
            }
            else if (asset.slot == "ui_control_hover")
            {
                themeControlHover = LoadThemeTexture(asset);
            }
            else if (asset.slot == "ui_control_active")
            {
                themeControlActive = LoadThemeTexture(asset);
            }
            else if (asset.slot == "metal_trim")
            {
                themeMetalTrim = LoadThemeTexture(asset);
            }
            else if (asset.slot == "board_frame")
            {
                themeBoardFrame = LoadThemeTexture(asset);
            }
        }
    }

    private static string ResourcePath(string assetReference)
    {
        int revisionSeparator = assetReference.LastIndexOf('@');
        return revisionSeparator > 0
            ? assetReference.Substring(0, revisionSeparator)
            : assetReference;
    }

    private static Texture2D LoadThemeTexture(ThemeAssetDto asset)
    {
        var texture = Resources.Load<Texture2D>(ResourcePath(asset.asset));
        if (texture == null)
        {
            Debug.LogWarning(
                "Theme texture unavailable for slot '" + asset.slot +
                "' (" + asset.asset + "); using the default UI style.");
        }
        return texture;
    }

    private void DrawCreationSurfaces()
    {
        var screenRect = new Rect(0, 0, Screen.width, Screen.height);
        CreationUiStyles.DrawBackdrop(screenRect, themeBackground);

        float horizontalMargin = Mathf.Min(20f, Screen.width * 0.05f);
        float verticalMargin = Mathf.Min(16f, Screen.height * 0.05f);
        float frameWidth = Mathf.Min(
            1180f,
            Mathf.Max(0f, Screen.width - 2f * horizontalMargin));
        var contentRect = new Rect(
            (Screen.width - frameWidth) * 0.5f,
            verticalMargin,
            frameWidth,
            Mathf.Max(0f, Screen.height - 2f * verticalMargin));
        GUI.Box(contentRect, GUIContent.none, CreationUiStyles.Frame);
        if (themePanel != null)
        {
            Color previousColor = GUI.color;
            GUI.color = new Color(1f, 1f, 1f, 0.08f);
            DrawTiledTexture(contentRect, themePanel);
            GUI.color = previousColor;
        }
        if (themeMetalTrim != null && Screen.width >= UiLayout.SmMax)
        {
            DrawMetalBorder(contentRect);
        }
        float inset = Screen.width < UiLayout.SmMax ? 10f : 16f;
        var innerRect = new Rect(
            contentRect.x + inset,
            contentRect.y + inset,
            Mathf.Max(0f, contentRect.width - 2f * inset),
            Mathf.Max(0f, contentRect.height - 2f * inset));
        editingAreaWidth = innerRect.width;
        editingAreaHeight = innerRect.height;
        GUILayout.BeginArea(innerRect);
    }

    private void DrawBoardFrame()
    {
        if (themeBoardFrame == null)
        {
            GUILayout.BeginArea(new Rect(12, 12, 340, 150));
            return;
        }
        if (boardFrameStyle == null)
        {
            boardFrameStyle = CreateFrameStyle(themeBoardFrame);
        }
        float margin = Mathf.Min(24f, Screen.width * 0.05f);
        float boardWidth = Mathf.Max(0f, Screen.width - 2f * margin);
        float boardHeight = Mathf.Max(0f, Screen.height - 2f * margin);
        GUI.Box(
            new Rect(margin, margin, boardWidth, boardHeight),
            GUIContent.none,
            boardFrameStyle);
        GUILayout.BeginArea(
            new Rect(
                margin + 12f,
                margin + 12f,
                Mathf.Min(340f, Mathf.Max(0f, boardWidth - 24f)),
                Mathf.Min(126f, Mathf.Max(0f, boardHeight - 24f))));
    }

    private static void DrawTiledTexture(Rect rect, Texture2D texture)
    {
        GUI.BeginGroup(rect);
        GUI.DrawTextureWithTexCoords(
            new Rect(0, 0, rect.width, rect.height),
            texture,
            new Rect(
                0,
                0,
                rect.width / texture.width,
                rect.height / texture.height),
            true);
        GUI.EndGroup();
    }

    private void DrawMetalBorder(Rect rect)
    {
        const float trim = 5f;
        GUI.DrawTexture(
            new Rect(rect.x, rect.y, rect.width, trim),
            themeMetalTrim,
            ScaleMode.StretchToFill,
            true);
        GUI.DrawTexture(
            new Rect(rect.x, rect.yMax - trim, rect.width, trim),
            themeMetalTrim,
            ScaleMode.StretchToFill,
            true);
        GUI.DrawTexture(
            new Rect(rect.x, rect.y, trim, rect.height),
            themeMetalTrim,
            ScaleMode.StretchToFill,
            true);
        GUI.DrawTexture(
            new Rect(rect.xMax - trim, rect.y, trim, rect.height),
            themeMetalTrim,
            ScaleMode.StretchToFill,
            true);
    }

    private static GUIStyle CreateFrameStyle(Texture2D texture)
    {
        return new GUIStyle(GUI.skin.box)
        {
            normal = { background = texture },
            border = new RectOffset(24, 24, 24, 24),
            padding = new RectOffset(0, 0, 0, 0)
        };
    }

    private static void ApplyStyleTexture(
        GUIStyle style,
        Texture2D normal,
        Texture2D hover,
        Texture2D active)
    {
        var normalTexture = normal ?? style.normal.background;
        style.normal.background = normalTexture;
        style.hover.background = hover ?? normalTexture;
        style.active.background = active ?? normalTexture;
        style.focused.background = hover ?? normalTexture;
        style.onNormal.background = normalTexture;
        style.onHover.background = hover ?? normalTexture;
        style.onActive.background = active ?? normalTexture;
        style.onFocused.background = hover ?? normalTexture;
    }

    private static void ApplyTextColor(GUIStyle style, Color color)
    {
        style.normal.textColor = color;
        style.hover.textColor = color;
        style.active.textColor = color;
        style.focused.textColor = color;
        style.onNormal.textColor = color;
        style.onHover.textColor = color;
        style.onActive.textColor = color;
        style.onFocused.textColor = color;
    }

    private bool TryGetThemeColor(string token, out Color color)
    {
        color = Color.white;
        if (activeTheme == null || activeTheme.tokens == null)
        {
            return false;
        }
        string value = token == "background"
            ? activeTheme.tokens.background
            : activeTheme.tokens.surface;
        return ColorUtility.TryParseHtmlString(value, out color);
    }

    private Color ThemeColor(string token, Color fallback)
    {
        return TryGetThemeToken(token, out var color) ? color : fallback;
    }

    private bool TryGetThemeToken(string token, out Color color)
    {
        color = Color.white;
        if (activeTheme == null || activeTheme.tokens == null)
        {
            return false;
        }
        string value;
        switch (token)
        {
            case "accent":
                value = activeTheme.tokens.accent;
                break;
            case "text":
                value = activeTheme.tokens.text;
                break;
            case "surface":
                value = activeTheme.tokens.surface;
                break;
            default:
                value = activeTheme.tokens.background;
                break;
        }
        return ColorUtility.TryParseHtmlString(value, out color);
    }

    private void RestoreThemeColors()
    {
        GUI.backgroundColor = Color.white;
        GUI.contentColor = Color.white;
        if (defaultSkin != null)
        {
            GUI.skin = defaultSkin;
        }
    }

    private void EnsureAssetTurntablePreview()
    {
        if (assetTurntablePreview == null)
        {
            var previewObj = new GameObject("AssetTurntablePreview");
            assetTurntablePreview = previewObj.AddComponent<AssetTurntablePreview>();
            assetTurntablePreview.Initialize();
        }
    }

    private void OpenAssetPreviewModal(int proposalIndex)
    {
        var proposals = reviewAdventure?.asset_generation?.proposals;
        if (proposals == null || proposals.Length == 0)
        {
            return;
        }
        currentAssetProposalIndex = Mathf.Clamp(proposalIndex, 0, proposals.Length - 1);
        EnsureAssetTurntablePreview();
        var proposal = proposals[currentAssetProposalIndex];
        if (proposal != null && proposal.mesh != null)
        {
            assetTurntablePreview.DisplayMesh(proposal.mesh, proposal.name);
        }
        assetPreviewModalOpen = true;
    }

    private void CloseAssetPreviewModal()
    {
        assetPreviewModalOpen = false;
        if (assetTurntablePreview != null)
        {
            assetTurntablePreview.Cleanup();
            Destroy(assetTurntablePreview.gameObject);
            assetTurntablePreview = null;
        }
    }

    private void DrawAssetProposalPreviewOverlay()
    {
        var screenRect = new Rect(0f, 0f, Screen.width, Screen.height);
        Color previousColor = GUI.color;
        GUI.color = new Color(0.035f, 0.03f, 0.04f, 0.97f);
        GUI.DrawTexture(screenRect, Texture2D.whiteTexture);
        GUI.color = previousColor;
        GUI.Box(screenRect, GUIContent.none, CreationUiStyles.Frame);

        float margin = Screen.width < UiLayout.SmMax ? 8f : 16f;
        float contentWidth = Mathf.Max(0f, Screen.width - 2f * margin);
        float contentHeight = Mathf.Max(0f, Screen.height - 2f * margin);

        GUILayout.BeginArea(new Rect(margin, margin, contentWidth, contentHeight));
        GUILayout.BeginVertical(GUI.skin.box);

        GUILayout.BeginHorizontal();
        GUILayout.Label("Asset proposal preview", CreationUiStyles.Title);
        GUILayout.FlexibleSpace();
        if (CreationUiStyles.TertiaryButton("Close preview"))
        {
            CloseAssetPreviewModal();
            GUILayout.EndHorizontal();
            GUILayout.EndVertical();
            GUILayout.EndArea();
            return;
        }
        GUILayout.EndHorizontal();

        var proposals = reviewAdventure?.asset_generation?.proposals;
        if (proposals == null || proposals.Length == 0)
        {
            GUILayout.Label("No asset proposals are available to preview.", CreationUiStyles.Caption);
            if (CreationUiStyles.SecondaryButton("Close"))
            {
                CloseAssetPreviewModal();
            }
            GUILayout.EndVertical();
            GUILayout.EndArea();
            return;
        }

        currentAssetProposalIndex = Mathf.Clamp(currentAssetProposalIndex, 0, proposals.Length - 1);
        SceneAssetProposalDto proposal = proposals[currentAssetProposalIndex];

        GUILayout.BeginHorizontal();
        if (CreationUiStyles.SecondaryButton("< Previous"))
        {
            currentAssetProposalIndex = (currentAssetProposalIndex - 1 + proposals.Length) % proposals.Length;
            EnsureAssetTurntablePreview();
            assetTurntablePreview.DisplayMesh(proposals[currentAssetProposalIndex].mesh, proposals[currentAssetProposalIndex].name);
        }
        GUILayout.Label("Proposal " + (currentAssetProposalIndex + 1) + " of " + proposals.Length + ": " + (proposal.name ?? proposal.component_id), CreationUiStyles.Section);
        if (CreationUiStyles.SecondaryButton("Next >"))
        {
            currentAssetProposalIndex = (currentAssetProposalIndex + 1) % proposals.Length;
            EnsureAssetTurntablePreview();
            assetTurntablePreview.DisplayMesh(proposals[currentAssetProposalIndex].mesh, proposals[currentAssetProposalIndex].name);
        }
        GUILayout.EndHorizontal();

        GUILayout.Space(8f);

        bool horizontalLayout = Screen.width >= UiLayout.SmMax;
        if (horizontalLayout)
        {
            GUILayout.BeginHorizontal(GUILayout.ExpandHeight(true));
        }

        float previewWidth = horizontalLayout ? Mathf.Clamp(contentWidth * 0.55f, 260f, 500f) : contentWidth;
        float previewHeight = horizontalLayout ? Mathf.Max(240f, contentHeight - 160f) : Mathf.Clamp(contentHeight * 0.45f, 180f, 320f);

        GUILayout.BeginVertical(GUI.skin.box, GUILayout.Width(previewWidth), GUILayout.Height(previewHeight));
        EnsureAssetTurntablePreview();
        if (assetTurntablePreview != null && assetTurntablePreview.PreviewTexture != null)
        {
            Rect previewRect = GUILayoutUtility.GetRect(previewWidth - 16f, previewHeight - 32f);
            GUI.DrawTexture(previewRect, assetTurntablePreview.PreviewTexture, ScaleMode.ScaleToFit);

            int controlId = GUIUtility.GetControlID(FocusType.Passive);
            Event evt = Event.current;
            if (evt.type == EventType.MouseDown && previewRect.Contains(evt.mousePosition))
            {
                GUIUtility.hotControl = controlId;
                evt.Use();
            }
            else if (evt.type == EventType.MouseDrag && GUIUtility.hotControl == controlId)
            {
                assetTurntablePreview.OnDrag(evt.delta);
                evt.Use();
            }
            else if (evt.type == EventType.MouseUp && GUIUtility.hotControl == controlId)
            {
                GUIUtility.hotControl = 0;
                evt.Use();
            }
            else if (evt.type == EventType.ScrollWheel && previewRect.Contains(evt.mousePosition))
            {
                assetTurntablePreview.OnZoom(evt.delta.y);
                evt.Use();
            }
            GUILayout.Label("Drag to rotate, scroll to zoom", CreationUiStyles.Caption);
        }
        else
        {
            GUILayout.Label("3D preview unavailable", CreationUiStyles.Caption);
        }
        GUILayout.EndVertical();

        if (horizontalLayout)
        {
            GUILayout.Space(12f);
        }

        GUILayout.BeginVertical(GUI.skin.box, GUILayout.ExpandWidth(true));
        GUILayout.Label("Component: " + (proposal.name ?? proposal.component_id), CreationUiStyles.Section);
        GUILayout.Label("Status: " + proposal.status, CreationUiStyles.Caption);
        if (!string.IsNullOrEmpty(proposal.asset_id))
        {
            GUILayout.Label("Asset ID: " + proposal.asset_id, CreationUiStyles.Caption);
        }
        if (!string.IsNullOrEmpty(proposal.type))
        {
            GUILayout.Label("Type: " + proposal.type, CreationUiStyles.Caption);
        }
        if (!string.IsNullOrEmpty(proposal.material))
        {
            GUILayout.Label("Material: " + proposal.material, CreationUiStyles.Caption);
        }
        if (!string.IsNullOrEmpty(proposal.style))
        {
            GUILayout.Label("Style: " + proposal.style, CreationUiStyles.Caption);
        }
        if (!string.IsNullOrEmpty(proposal.provider) || !string.IsNullOrEmpty(proposal.model))
        {
            GUILayout.Label("Provenance: " + FormatModelProvenance(proposal.provider, proposal.model), CreationUiStyles.Caption);
        }

        GUILayout.FlexibleSpace();

        if (proposal.status == "draft")
        {
            GUILayout.BeginHorizontal();
            if (CreationUiStyles.PrimaryButton("Accept proposal"))
            {
                StartCoroutine(ReviewSceneAssetProposal(proposal.proposal_id, "accept"));
            }
            if (CreationUiStyles.SecondaryButton("Reject proposal"))
            {
                StartCoroutine(ReviewSceneAssetProposal(proposal.proposal_id, "reject"));
            }
            GUILayout.EndHorizontal();
        }
        else
        {
            GUILayout.Label("Decision: " + proposal.status, CreationUiStyles.Status);
        }

        GUILayout.EndVertical();

        if (horizontalLayout)
        {
            GUILayout.EndHorizontal();
        }

        GUILayout.EndVertical();
        GUILayout.EndArea();
    }

    private static GUIStyle ErrorStyle()
    {
        return new GUIStyle(GUI.skin.label)
        {
            normal = { textColor = new Color(1f, 0.55f, 0.4f) },
            wordWrap = true
        };
    }
}

public sealed class RuntimeClientBootstrap : MonoBehaviour
{
    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    private static void CreateRuntimeClient()
    {
        if (FindAnyObjectByType<CharacterCreationClient>() != null)
        {
            return;
        }
        var root = new GameObject("Universal RPG Client");
        var tacticalObject = new GameObject("Tactical Projection");
        var immersiveObject = new GameObject("Immersive Projection");
        tacticalObject.transform.SetParent(root.transform);
        immersiveObject.transform.SetParent(root.transform);
        var tactical = tacticalObject.AddComponent<TacticalProjection>();
        var immersive = immersiveObject.AddComponent<ImmersiveProjection>();
        root.AddComponent<CharacterCreationClient>().Configure(tactical, immersive);
    }
}
