using System;
using UnityEngine;

[Serializable]
public class SessionSnapshotDto
{
    public string session_id;
    public string location_id;
    public EntityDto[] entities;
    public TilemapDto tilemap;
    public MapLinkDto[] transitions;
    public SceneComponentDto[] scene_components;
}

[Serializable]
public class SceneComponentDto
{
    public string component_id;
    public string name;
    public string asset_id;
    public string resource;
    public string certainty;
    public PositionDto position;
    public ProceduralMeshDto mesh;
}

[Serializable]
public class ProceduralMeshDto
{
    public Vector3[] vertices;
    public int[] triangles;
    public string color;
    public string[] materials;
    public int[] triangle_materials;
}

[Serializable]
public class JourneyMoveRequestDto
{
    public MapPointDto position;
}

[Serializable]
public class JourneyTransitionRequestDto
{
    public int index;
}

[Serializable]
public class TilemapDto
{
    public int width;
    public int height;
    public TileDto[] tiles;
}

[Serializable]
public class TileDto
{
    public int x;
    public int y;
    public string terrain;
    public bool walkable;
    public bool blocks_vision;
}

[Serializable]
public class EntityDto
{
    public string id;
    public string kind;
    public string name;
    public PositionDto position;
    public int hit_points;
    public string animation_state;
    public CharacterPresentationDto presentation;
}

[Serializable]
public class BoneScaleDto
{
    public string bone;
    public float x;
    public float y;
    public float z;
}

[Serializable]
public class NamedStringDto
{
    public string name;
    public string value;
}

[Serializable]
public class NamedStringArrayDto
{
    public string name;
    public string[] values;
}

[Serializable]
public class ModelRecipeDto
{
    public string race_profile;
    public string race_choice_id;
    public string gender_presentation;
    public BoneScaleDto[] bone_scales_list;
    public NamedStringDto[] slices_list;
    public NamedStringDto[] sockets_list;
    public NamedStringDto[] palette_tints_list;
    public NamedStringArrayDto[] appearance_color_options_list;

    public string GetPaletteTint(string tintName)
    {
        if (palette_tints_list == null) return null;
        for (int i = 0; i < palette_tints_list.Length; i++)
        {
            if (palette_tints_list[i] != null && palette_tints_list[i].name == tintName)
                return palette_tints_list[i].value;
        }
        return null;
    }

    public string[] GetAppearanceColorOptions(string tintName)
    {
        if (appearance_color_options_list == null) return null;
        for (int i = 0; i < appearance_color_options_list.Length; i++)
        {
            if (appearance_color_options_list[i] != null &&
                appearance_color_options_list[i].name == tintName)
                return appearance_color_options_list[i].values;
        }
        return null;
    }

    public string GetSlice(string slotName, string fallback = null)
    {
        if (slices_list == null) return fallback;
        for (int i = 0; i < slices_list.Length; i++)
        {
            if (slices_list[i] != null && slices_list[i].name == slotName)
                return slices_list[i].value;
        }
        return fallback;
    }

    public string GetSocket(string socketName, string fallback = null)
    {
        if (sockets_list == null) return fallback;
        for (int i = 0; i < sockets_list.Length; i++)
        {
            if (sockets_list[i] != null && sockets_list[i].name == socketName)
                return sockets_list[i].value;
        }
        return fallback;
    }

    public Vector3 GetBoneScale(string boneName, Vector3 fallback)
    {
        if (bone_scales_list == null) return fallback;
        for (int i = 0; i < bone_scales_list.Length; i++)
        {
            if (bone_scales_list[i] != null && bone_scales_list[i].bone == boneName)
                return new Vector3(bone_scales_list[i].x, bone_scales_list[i].y, bone_scales_list[i].z);
        }
        return fallback;
    }
}

[Serializable]
public class AppearanceColorUpdateRequestDto
{
    public string tint_name;
    public string color;
}

[Serializable]
public class CharacterPresentationDto
{
    public string portrait;
    public string token;
    public string token_frame;
    public string model;
    public float scale;
    public string animation_style;
    public string gender_presentation;
    public ModelRecipeDto model_recipe;
}

[Serializable]
public class ThemeTokensDto
{
    public string background;
    public string surface;
    public string primary;
    public string secondary;
    public string accent;
    public string text;
}

[Serializable]
public class ThemeAssetDto
{
    public string slot;
    public string asset;
}

[Serializable]
public class ThemeDiagnosticDto
{
    public string code;
    public string slot;
    public string asset;
}

[Serializable]
public class ThemeDto
{
    public ThemeTokensDto tokens;
    public ThemeAssetDto[] assets;
    public ThemeDiagnosticDto[] diagnostics;
}

[Serializable]
public class PositionDto
{
    public int x;
    public int y;
    public int z;
}

[Serializable]
public class AudioCueDto
{
    public string sound_ref;
    public PositionDto position;
    public float volume;
    public bool spatial;
}

[Serializable]
public class FxCueDto
{
    public string particle_ref;
    public PositionDto position;
    public PositionDto origin;
    public float duration;
    public float aoe_radius;
}

[Serializable]
public class AnimationCueDto
{
    public string entity_id;
    public string clip;
    public float duration;
}

[Serializable]
public class SessionEventDto
{
    public string id;
    public string type;
    public string actor_id;
    public string target_id;
    public PositionDto position;
    public int amount;
    public string damage_type;
    public AnimationCueDto animation_cue;
    public AudioCueDto audio_cue;
    public FxCueDto fx_cue;
}

[Serializable]
public class SessionEnvelopeDto
{
    public SessionSnapshotDto snapshot;
    public SessionEventDto[] events;
    public ThemeDto theme;
}

[Serializable]
public class RulesetOptionDto
{
    public string id;
    public string version;
    public string name;
    public ThemeDto theme;
    public CharacterTemplateOptionDto[] templates;
}

[Serializable]
public class CharacterTemplateOptionDto
{
    public string id;
    public string name;
}

[Serializable]
public class RulesetListDto
{
    public RulesetOptionDto[] rulesets;
}

[Serializable]
public class AdventureOptionDto
{
    public string id;
    public string ruleset_id;
    public string source_revision;
    public string title;
    public string description;
    public string presentation;
    public bool has_text_source;
    public int required_level;
    public int recommended_level_min;
    public int recommended_level_max;
    public int party_size;
    public int party_size_max;
    public AdventureAnalysisStagesDto analysis_stages;
    public SceneAssetGenerationDto asset_generation;
    public SceneDraftGenerationDto scene_generation;
    public AcceptedSceneDto generated_scene;
    public LocationSceneStatusDto[] location_scene_status;
    public AdventureLocationDto[] locations;
    public string starting_location;
    public MapAnalysisDto map_analysis;
    public NarrativeFallbackDto narrative_fallback;
}

[Serializable]
public class RegenerationTargetDto
{
    public string target_kind;
    public string target_id;
    public string status;
    public string error;
    public string source_revision;
    public string result_revision;
}

[Serializable]
public class RegenerationJobDto
{
    public string job_id;
    public string status;
    public string error;
    public string target_kind;
    public string target_id;
    public bool all_drafts;
    public string source_revision;
    public RegenerationTargetDto[] targets;
    public string started_at;
    public string updated_at;
    public string finished_at;
}

[Serializable]
public class RegenerationRequestDto
{
    public string target_kind;
    public string target_id;
    public string source_revision;
    public bool all_drafts;
}

[Serializable]
public class AdventureAnalysisStagesDto
{
    public AnalysisStageDto extraction;
    public ImageAnalysisStageDto image_analysis;
    public TextAnalysisStageDto text_analysis;
    public BlueprintStageDto blueprint;
    public NarrativeStageDto narrative_metadata;
    public NarrativeStageDto narrative_locations;
    public NarrativeStageDto narrative_entities;
    public NarrativeStageDto narrative_location_evidence;
    public NarrativeStageDto narrative_relationships;
}

[Serializable]
public class AnalysisStageDto
{
    public string status;
    public string[] depends_on;
    public string source_revision;
    public string provider;
    public string model;
    public string error;
}

[Serializable]
public class NarrativeStageDto
{
    public string status;
    public string[] depends_on;
    public string source_revision;
    public string provider;
    public string model;
    public string error;
    public string[] warnings;
    public NarrativeStageResultDto result;
}

[Serializable]
public class NarrativeStageResultDto
{
    public NarrativeStagePayloadDto result;
    public string provider;
    public string model;
    public string[] warnings;
}

[Serializable]
public class NarrativeStagePayloadDto
{
    public NarrativeEntityDto[] entities;
    public NarrativeLocationDto[] locations;
    public NarrativeObservationDto[] observations;
    public NarrativeRelationshipDto[] relationships;
    public NarrativeNormalizedDto normalized;
}

[Serializable]
public class NarrativeEntityDto
{
    public string id;
    public string name;
    public string kind;
    public string role;
    public string location_id;
    public string location_resolution;
    public string unresolved_location;
    public string placement;
    public NarrativeInteractionDto[] interactions;
}

[Serializable]
public class NarrativeInteractionDto
{
    public string trigger;
    public string response;
    public BlueprintEvidenceDto evidence;
}

[Serializable]
public class NarrativeLocationDto
{
    public string id;
    public string name;
    public string[] aliases;
}

[Serializable]
public class NarrativeObservationDto
{
    public string location;
    public string kind;
    public string description;
    public string placement;
}

[Serializable]
public class NarrativeRelationshipDto
{
    public string from_location_id;
    public string to_location_id;
    public string kind;
}

[Serializable]
public class NarrativeNormalizedDto
{
    public NarrativeEntityDto[] entities;
    public NarrativeLocationDto[] locations;
}

[Serializable]
public class LocationSceneStatusDto
{
    public string location_id;
    public string location_name;
    public string status;
    public string error;
    public string[] warnings;
}

[Serializable]
public class ImageAnalysisStageDto
{
    public string status;
    public string error;
    public ImageAnalysisPageDto[] result;
}

[Serializable]
public class ImageAnalysisPageDto
{
    public int page;
    public bool relevant;
    public string error;
    public string provider;
    public string model;
}

[Serializable]
public class TextAnalysisStageDto
{
    public string status;
    public string error;
    public TextAnalysisResultDto result;
}

[Serializable]
public class TextAnalysisResultDto
{
    public bool extraction_complete;
    public string analysis_revision;
    public TextAnalysisChunkDto[] chunks;
}

[Serializable]
public class TextAnalysisChunkDto
{
    public int page;
    public int start;
    public int end;
    public string passage;
    public string error;
    public string provider;
    public string model;
    public TextEvidencePageRangeDto[] page_ranges;
    public RejectedTextObservationDto[] rejected_observations;
}

[Serializable]
public class TextEvidencePageRangeDto
{
    public int start;
    public int end;
    public int page;
}

[Serializable]
public class RejectedTextObservationDto
{
    public string id;
    public string status;
    public string reason;
    public string observation_display;
}

[Serializable]
public class EvidenceDiscardRequestDto
{
    public string id;
    public string source_revision;
    public string analysis_revision;
    public string action;
}

[Serializable]
public class EvidenceCorrectionRequestDto
{
    public string id;
    public string source_revision;
    public string analysis_revision;
    public string action;
    public string quote;
}

[Serializable]
public class BlueprintStageDto
{
    public string status;
    public string error;
    public SceneBlueprintDto result;
}

[Serializable]
public class SceneBlueprintDto
{
    public string revision;
    public bool partial;
    public string[] errors;
    public BlueprintLocationDto[] locations;
    public BlueprintLayoutDto layout;
    public BlueprintStartingLocationDto[] starting_locations;
    public BlueprintComponentDto[] unassigned;
}

[Serializable]
public class BlueprintLayoutDto
{
    public string status;
    public int width;
    public int height;
    public BlueprintSpaceDto[] spaces;
    public BlueprintConnectionDto[] connections;
    public BlueprintModelProvenanceDto provenance;
}

[Serializable]
public class BlueprintModelProvenanceDto
{
    public string provider;
    public string model;
}

[Serializable]
public class BlueprintSpaceDto
{
    public string location_id;
    public int x;
    public int y;
    public string certainty;
}

[Serializable]
public class BlueprintConnectionDto
{
    public string from_location_id;
    public string to_location_id;
    public string certainty;
}

[Serializable]
public class BlueprintStartingLocationDto
{
    public string location_id;
    public string name;
    public bool source_supported;
    public BlueprintEvidenceDto[] evidence;
}

[Serializable]
public class BlueprintLocationDto
{
    public string id;
    public string name;
    public BlueprintComponentDto[] components;
    public BlueprintConflictDto[] conflicts;
    public BlueprintEvidenceDto[] evidence;
    public bool source_supported;
}

[Serializable]
public class BlueprintComponentDto
{
    public string id;
    public string kind;
    public string description;
    public string certainty;
    public string verification;
    public BlueprintEvidenceDto[] evidence;
}

[Serializable]
public class BlueprintEvidenceDto
{
    public string stage;
    public int page;
    public string quote;
    public string provider;
    public string model;
}

[Serializable]
public class BlueprintConflictDto
{
    public string[] observation_ids;
    public string reason;
    public string status;
}

[Serializable]
public class SceneAssetReadinessDto
{
    public bool ready;
    public string location_id;
    public string[] blockers;
    public MissingSceneAssetDto[] unresolved;
    public SceneAssetMatchDto[] matches;
}

[Serializable]
public class MissingSceneAssetDto
{
    public string component_id;
    public string kind;
    public string description;
}

[Serializable]
public class SceneAssetMatchDto
{
    public string component_id;
    public string asset_id;
    public string name;
    public string resource;
    public string source;
}

[Serializable]
public class SceneAssetGenerationDto
{
    public string status;
    public string error;
    public string job_id;
    public string location_id;
    public SceneAssetProposalDto[] proposals;
}

[Serializable]
public class SceneAssetProposalDto
{
    public string proposal_id;
    public string asset_id;
    public string component_id;
    public string name;
    public string status;
    public string location_id;
    public ProceduralMeshDto mesh;
    public string material;
    public string style;
    public string type;
    public string provider;
    public string model;
}

[Serializable]
public class SceneDraftGenerationDto
{
    public string status;
    public string error;
    public string job_id;
    public string location_id;
    public string[] warnings;
    public SceneDraftDto[] drafts;
}

[Serializable]
public class SceneDraftDto
{
    public string draft_id;
    public string location_id;
    public string status;
    public string review_status;
    public string blueprint_revision;
    public string geometry_certainty;
    public string fallback_reason;
    public SceneProvenanceDto provenance;
    public MapGridDto grid;
    public MapPointDto entry_anchor;
    public ScenePlacementDto[] placements;
}

[Serializable]
public class SceneProvenanceDto
{
    public string provider;
    public string model;
    public bool fallback;
    public bool repair_attempted;
    public string model_error;
}

[Serializable]
public class ScenePlacementDto
{
    public string component_id;
    public int x;
    public int y;
    public string certainty;
}

[Serializable]
public class AcceptedSceneDto
{
    public string location_id;
    public string review_status;
    public string geometry_certainty;
}

[Serializable]
public class SceneAssetReadinessRequestDto
{
    public string location_id;
}

[Serializable]
public class SceneGenerationRequestDto
{
    public string location_id;
}

[Serializable]
public class SceneAssetReviewRequestDto
{
    public string[] proposal_ids;
    public string decision;
}

[Serializable]
public class SceneDraftReviewRequestDto
{
    public string draft_id;
    public string decision;
    public MapGridDto grid;
    public MapPointDto entry_anchor;
    public ScenePlacementDto[] placements;
}

[Serializable]
public class SceneDraftRejectRequestDto
{
    public string draft_id;
    public string decision;
}

[Serializable]
public class AdventureRecordResponseDto
{
    public AdventureOptionDto adventure;
}

[Serializable]
public class SceneAssetJobDto
{
    public string job_id;
    public string status;
    public string error;
    public SceneAssetProposalDto[] proposals;
}

[Serializable]
public class SceneDraftJobDto
{
    public string job_id;
    public string status;
    public string error;
    public string[] warnings;
    public SceneDraftDto[] drafts;
}

[Serializable]
public class NarrativeTileDto
{
    public int x;
    public int y;
    public bool walkable;
}

[Serializable]
public class NarrativeFallbackDto
{
    public MapPointDto entry_anchor;
    public MapLinkDto[] links;
    public NarrativeTileDto[] tiles;
}

[Serializable]
public class NarrativeFallbackReviewDto
{
    public bool has_entry;
    public MapPointDto entry_anchor;
    public MapLinkDto[] links;
}

[Serializable]
public class AdventureReviewResponseDto
{
    public AdventureOptionDto adventure;
    public NarrativeFallbackDto fallback;
}

[Serializable]
public class AdventureTextDto
{
    public string text;
    public bool complete;
}

[Serializable]
public class MapAnalysisDto
{
    public string[] warnings;
    public bool has_pdf_source;
}

[Serializable]
public class MapAnalysisJobDto
{
    public string job_id;
    public string status;
    public string message;
    public AdventureOptionDto adventure;
}

[Serializable]
public class AdventureLocationDto
{
    public string id;
    public string name;
    public string status;
    public MapSourceDto source;
    public MapGridDto grid;
    public MapGridHintDto grid_hint;
    public MapPointDto entry_anchor;
    public MapLinkDto[] links;
    public string issue;
}

[Serializable]
public class MapSourceDto
{
    public int page;
    public int[] page_bounds;
    public string image;
    public int width;
    public int height;
}

[Serializable]
public class MapGridHintDto
{
    public int width;
    public int height;
    public int[] bounds;
}

[Serializable]
public class MapGridDto
{
    public int width;
    public int height;
    public int[] bounds;
    public float confidence;
    public MapCellDto[] cells;
    public string status;
}

[Serializable]
public class MapCellDto
{
    public int x;
    public int y;
    public string kind;
    public float confidence;
}

[Serializable]
public class MapPointDto
{
    public int x;
    public int y;
}

[Serializable]
public class MapLinkDto
{
    public MapPointDto source;
    public string destination_location;
    public MapPointDto destination_entry;
}

[Serializable]
public class MapLocationReviewDto
{
    public string id;
    public string status;
    public bool has_grid;
    public MapGridDto grid;
    public bool has_entry;
    public MapPointDto entry_anchor;
    public MapLinkDto[] links;
}

[Serializable]
public class AdventureReviewRequestDto
{
    public MapLocationReviewDto[] locations;
    public string starting_location;
    public NarrativeFallbackReviewDto fallback;
}

[Serializable]
public class AdventureListDto
{
    public AdventureOptionDto[] adventures;
}

[Serializable]
public class IngestAdventureTextRequestDto
{
    public string text;
}

[Serializable]
public class IngestAdventurePdfRequestDto
{
    public string pdf_base64;
}

[Serializable]
public class AdventureIngestResponseDto
{
    public AdventureOptionDto adventure;
}

[Serializable]
public class AdventurePartyRequestDto
{
    public string character_id;
}

[Serializable]
public class AdventurePartySizeRequestDto
{
    public string character_id;
    public int party_size;
}

[Serializable]
public class AdventurePartyResponseDto
{
    public AdventurePartyDto party;
}

[Serializable]
public class AdventurePartyDto
{
    public string campaign_id;
    public string adventure_id;
    public string primary_character_id;
    public int primary_level;
    public int party_size;
    public CampaignNpcDto[] npcs;
}

[Serializable]
public class CampaignNpcDto
{
    public string id;
    public string name;
    public string role;
    public string description;
    public bool player_controlled;
    public bool alive;
}

[Serializable]
public class CreationOptionDto
{
    public string id;
    public string label;
    public string parent_id;
    public string detail;
    public string description;
    public CreationPrerequisiteDto[] prerequisites;
    public bool trained_only;
    public bool is_class_skill;
    public int maximum_ranks;
    public int cost_per_rank;
    public float ranks;
    public bool language_skill;
}

[Serializable]
public class CreationPrerequisiteDto
{
    public string rule;
    public string definition_id;
    public string skill_id;
    public int minimum;
    public string description;
}

[Serializable]
public class CreationFieldDto
{
    public string id;
    public string label;
    public string type;
    public string attribute;
    public string category;
    public string definition_type;
    public string skill_selection;
    public string target;
    public string slot;
    public int minimum;
    public int maximum;
    public int minimum_length;
    public int maximum_length;
    public bool required;
    public bool multiple;
    public int max_selections;
    public AbilityRollConfigurationDto roll;
    public CreationOptionDto[] options;
}

[Serializable]
public class AbilityRollConfigurationDto
{
    public int dice_count;
    public int die_sides;
    public int drop_lowest;
    public bool allow_reroll;
}

[Serializable]
public class CreationStepDto
{
    public string id;
    public string label;
    public CreationFieldDto[] fields;
}

[Serializable]
public class StepSelectionRequestDto
{
    public string step_id;
}

[Serializable]
public class CreationFlowDto
{
    public string[] validation_rules;
    public CreationStepDto[] steps;
    public CreationScoreGroupDto[] score_groups;
}

[Serializable]
public class CreationScoreGroupDto
{
    public string id;
    public string[] field_ids;
    public bool allow_reroll;
}

[Serializable]
public class RulesetFlowDto
{
    public string ruleset_id;
    public CreationFlowDto creation_flow;
    public CharacterTemplateOptionDto[] templates;
    public ThemeDto theme;
}

[Serializable]
public class DraftFieldValueDto
{
    public string field_id;
    public string text_value;
    public string[] selected_values;
    public SkillAllocationDto skill_allocation;
    public float number_value;
    public bool is_number;
    public int[] roll_dice;
    public int[] roll_dropped;
    public int roll_score;
    public int roll_count;
}

[Serializable]
public class SkillAllocationDto
{
    public string class_name;
    public int available_points;
    public float spent_points;
    public SkillAllocationOptionDto[] options;
}

[Serializable]
public class SkillAllocationOptionDto
{
    public string skill_id;
    public string label;
    public string detail;
    public bool is_class_skill;
    public int maximum_ranks;
    public int cost_per_rank;
    public float ranks;
    public bool language_skill;
}

[Serializable]
public class SkillRankEntryDto
{
    public string skill_id;
    public float ranks;
}

[Serializable]
public class SkillRanksFieldRequestDto
{
    public string field_id;
    public SkillRankEntryDto[] value;
}

[Serializable]
public class DraftRecordDto
{
    public string id;
    public string name;
    public string ruleset_id;
    public int current_step_index;
    public string current_step_id;
    public string template_id;
    public AbilityRollEventDto[] ability_roll_events;
    public EquipmentStateDto equipment_state;
    public CharacterPresentationDto presentation;
    public ModelRecipeDto model_recipe;
}

[Serializable]
public class AbilityRollEventDto
{
    public string scope;
    public string field_id;
    public string group_id;
}

[Serializable]
public class ValidationIssueDto
{
    public string code;
    public string severity;
    public string path;
    public string message;
}

[Serializable]
public class ReviewDto
{
    public bool can_finalize;
    public ValidationIssueDto[] issues;
}

[Serializable]
public class ShopCurrencyDenominationDto
{
    public string id;
    public string name;
    public string abbreviation;
    public int value;
}

[Serializable]
public class ShopCurrencyDto
{
    public string id;
    public string name;
    public string abbreviation;
    public string base_unit;
    public ShopCurrencyDenominationDto[] denominations;
}

[Serializable]
public class ShopItemDto
{
    public string id;
    public string name;
    public int cost;
    public string description;
    public string[] equipment_slots;
    public string image_asset;
    public string source_reference;
    public ShopItemDetailDto[] details;
}

[Serializable]
public class ShopItemDetailDto
{
    public string label;
    public string value;
}

[Serializable]
public class EquipmentItemInstanceDto
{
    public string instance_id;
    public string item_id;
    public string slot;
}

[Serializable]
public class EquipmentStateDto
{
    public string wealth_method;
    public string wealth_definition_id;
    public int starting_wealth;
    public int remaining_wealth;
    public int[] wealth_roll;
    public EquipmentItemInstanceDto[] items;
    public bool template_migration_complete;
}

[Serializable]
public class EquipmentShopDto
{
    public ShopCurrencyDto currency;
    public string wealth_definition_type;
    public string data_status;
    public string data_note;
    public string[] source_references;
    public ShopItemDto[] catalog;
    public EquipmentStateDto state;
}

[Serializable]
public class DraftResponseDto
{
    public DraftRecordDto draft;
    public ModelRecipeDto model_recipe;
    public string current_step;
    public bool requires_gender_presentation;
    public DraftFieldValueDto[] field_values;
    public ReviewDto review;
    public ThemeDto theme;
    public EquipmentShopDto equipment_shop;
    public PortraitPackDto[] portrait_packs;
    public GeneratedPortraitDto[] generated_portraits;
    public PortraitGenerationDto portrait_generation;
}

[Serializable]
public class PortraitGenerationDto
{
    public PortraitGenerationConfigurationDto configuration;
    public GeneratedPortraitDto candidate;
    public GeneratedPortraitDto applied;
}

[Serializable]
public class GeneratePortraitRequestDto
{
    public string description;
}

[Serializable]
public class PortraitGenerationConfigurationDto
{
    public bool comfyui_configured;
    public string comfyui_destination;
    public string comfyui_workflow;
    public string comfyui_model;
    public string comfyui_terms;
    public bool ollama_enabled;
    public string ollama_destination;
    public string ollama_model;
    public string ollama_terms;
}

[Serializable]
public class GeneratedPortraitDto
{
    public string candidate_id;
    public string portrait_id;
    public string reference;
    public string image_url;
    public string content_type;
    public GeneratedPortraitProvenanceDto provenance;
}

[Serializable]
public class GeneratedPortraitProvenanceDto
{
    public string source;
    public string workflow;
    public string image_model;
    public string ollama_model;
    public string ollama_terms;
    public string created_at;
    public string description;
    public string source_terms;
}

[Serializable]
public class PortraitPackDto
{
    public string id;
    public string version;
    public string kind;
    public string name;
    public string[] compatible_rulesets;
    public PortraitOptionDto[] portraits;
}

[Serializable]
public class PortraitOptionDto
{
    public string id;
    public int revision;
    public string asset_reference;
    public string name;
    public string description;
    public string[] tags;
    public string resource_path;
    public string source;
    public string attribution;
    public string license;
    public string license_url;
}

[Serializable]
public class DraftListDto
{
    public DraftRecordDto[] drafts;
}

[Serializable]
public class CreateDraftRequestDto
{
    public string ruleset_id;
    public string name;
    public string policy;
    public string template_id;
}

[Serializable]
public class StringFieldRequestDto
{
    public string field_id;
    public string value;
}

[Serializable]
public class IntegerFieldRequestDto
{
    public string field_id;
    public int value;
}

[Serializable]
public class RollFieldRequestDto
{
    public string field_id;
}

[Serializable]
public class RollGroupRequestDto
{
    public string group_id;
}

[Serializable]
public class FloatFieldRequestDto
{
    public string field_id;
    public float value;
}

[Serializable]
public class MultipleChoiceFieldRequestDto
{
    public string field_id;
    public string[] value;
}

[Serializable]
public class FinalizedCharacterDto
{
    public CharacterRecordDto character;
}

[Serializable]
public class CharacterRecordDto
{
    public string id;
    public string name;
    public EquipmentStateDto equipment_state;
}

[Serializable]
public class StartingWealthRequestDto
{
    public string method;
}

[Serializable]
public class PurchaseEquipmentRequestDto
{
    public string item_id;
}

[Serializable]
public class EquipItemRequestDto
{
    public string instance_id;
    public string slot;
}

[Serializable]
public class UnequipItemRequestDto
{
    public string instance_id;
}
