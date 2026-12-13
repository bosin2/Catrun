#include "LevelFlow/CatrunLevelFixSubsystem.h"

#include "LevelFlow/CatrunWallTransparencyController.h"
#include "Monster/CatrunCandle.h"
#include "Components/PrimitiveComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "HAL/IConsoleManager.h"
#include "Materials/Material.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "TimerManager.h"

DEFINE_LOG_CATEGORY_STATIC(LogCatrunLevelFix, Log, All);

static TAutoConsoleVariable<int32> CVarCatrunWallDither(
	TEXT("catrun.LevelFix.WallDither"), 2,
	TEXT("Which copy replaces the always-translucent wall materials when a level starts. 2 (default): front fade - smooth translucency that keeps only the front-most wall layer (custom depth). 1: dither-masked copies (noisy under TSR, comparison only). 0: keep the originals. Takes effect on the next level start."));

static TAutoConsoleVariable<float> CVarCatrunWallFadeStrength(
	TEXT("catrun.LevelFix.WallFadeStrength"), 0.65f,
	TEXT("How far a wall in front of the cat fades: 1 = the original fade (10-12% of the wall left, which reads almost invisible once dithered), 0 = no fade. 0.65 (default) keeps about 40%, close to how the old translucent walls read. Applies live."));

namespace
{
	const FName FadeStrengthParam(TEXT("DitherFadeStrength"));
	const TCHAR* DitherRoot = TEXT("/Game/Systems/Camera/Occlusion/DitherMasked/");
	const TCHAR* FrontFadeRoot = TEXT("/Game/Systems/Camera/Occlusion/FrontFade/");
	const TCHAR* Stage3Uniform[] = {
		TEXT("01e4c55a2330"), TEXT("072e223032fc"), TEXT("4d1f6bd5adc5"), TEXT("5401b55e8b82"), TEXT("72cd9beeae53"),
		TEXT("8767321a9e9c"), TEXT("ad95d69e3d52"), TEXT("b605e696694e"), TEXT("c23d967537f8"), TEXT("d4022dc3fa29"),
		TEXT("e5cab6329534"), TEXT("f65f2f78a42d"), TEXT("fbc7a50042f7") };

	void AddPair(TMap<TSoftObjectPtr<UMaterialInterface>, TSoftObjectPtr<UMaterialInterface>>& Map, const FString& Source,
		const TCHAR* Root, const TCHAR* Suffix)
	{
		const FString Name = FPaths::GetBaseFilename(Source);
		const FString Copy = Name + Suffix;
		Map.Add(TSoftObjectPtr<UMaterialInterface>(FSoftObjectPath(Source + TEXT(".") + Name)),
			TSoftObjectPtr<UMaterialInterface>(FSoftObjectPath(FString(Root) + Copy + TEXT(".") + Copy)));
	}

	FString MapName(const UWorld& World)
	{
		return UWorld::RemovePIEPrefix(World.GetOutermost()->GetName());
	}
}

UCatrunLevelFixSettings::UCatrunLevelFixSettings()
{
	TArray<FString> Sources = {
		TEXT("/Game/Systems/Camera/Occlusion/Materials/M_WallSilhouette"),
		TEXT("/Game/Environment/Tutorial/Passages/CatHoleWallExtension20261125/Materials/M_CatHoleApproachSilhouette"),
		TEXT("/Game/Environment/Stage2/Architecture/Walls/Materials/M_Stage2_Walls_Occlusion") };
	for (const TCHAR* Id : Stage3Uniform)
		Sources.Add(FString(TEXT("/Game/Environment/Stage3/UserRevision20261204/Run_wall_uniform01/M_Uniform_")) + Id);
	for (const FString& Source : Sources)
	{
		AddPair(WallDitherReplacements, Source, DitherRoot, TEXT("_DitherMasked"));
		AddPair(WallFrontFadeReplacements, Source, FrontFadeRoot, TEXT("_FrontFade"));
	}
	// 2026-12-13 (user: "light behind the outer walls breaks into black pixels, like lag"): the masked occluders
	// (doors, gate frame, bookshelf, Stage3 props) faded with DitherTemporalAA down to ~12 %, which TSR cannot
	// resolve while the camera moves. Their front-fade copies (Scripts/CineSets/RenderBlock20261213/
	// make_prop_front_fade.py) keep the same fade value as smooth translucency.
	const TCHAR* S3 = TEXT("/Game/Environment/Stage3/");
	const TCHAR* Props[] = {
		TEXT("GothicRevision_20261125/CameraReadability/M_Cutaway_d4022dc3fa29"),
		TEXT("GothicRevision_20261125/CameraReadability/M_Cutaway_c23d967537f8"),
		TEXT("GothicRevision_20261125/CameraReadability/M_Cutaway_ad95d69e3d52"),
		TEXT("GothicRevision_20261125/CameraReadability/M_Cutaway_72cd9beeae53"),
		TEXT("FinalGuard/Materials/M_S3_wood_Occlusion"), TEXT("FinalGuard/Materials/M_S3_steel_Occlusion"),
		TEXT("FinalGuard/Materials/M_S3_steel_DeviceReadability"), TEXT("FinalGuard/Materials/M_S3_mortar_Occlusion"),
		TEXT("FinalGuard/Materials/M_S3_limestone_Occlusion"), TEXT("FinalGuard/Materials/M_S3_limestone_DeviceReadability"),
		TEXT("FinalGuard/Materials/M_S3_leather_Occlusion"), TEXT("FinalGuard/Materials/M_S3_iron_Occlusion"),
		TEXT("FinalGuard/Materials/M_S3_iron_DeviceReadability"), TEXT("FinalGuard/Materials/M_S3_guard_pennon_Occlusion"),
		TEXT("FinalGuard/Materials/M_S3_grand_pennon_Occlusion"), TEXT("FinalGuard/Materials/M_S3_dressed_stone_Occlusion"),
		TEXT("FinalGuard/Materials/M_S3_dressed_stone_DeviceReadability"), TEXT("FinalGuard/Materials/M_S3_cloth_Occlusion"),
		TEXT("FinalGuard/Materials/M_S3_brass_Occlusion"),
		TEXT("ColorCorrection_20261125/Parents/M_CC_S3_wood_Occlusion_26898ef3"),
		TEXT("ColorCorrection_20261125/Parents/M_CC_S3_limestone_Occlusion_32f0a66c"),
		TEXT("ColorCorrection_20261125/Parents/M_CC_S3_iron_Occlusion_d9ab5f17"),
		TEXT("ColorCorrection_20261125/Parents/M_CC_S3_iron_DeviceReadability_9aa6b255"),
		TEXT("ColorCorrection_20261125/Parents/M_CC_S3_guard_pennon_Occlusion_e0fc6a85"),
		TEXT("ColorCorrection_20261125/Parents/M_CC_S3_grand_pennon_Occlusion_8cd23a7f"),
		TEXT("ColorCorrection_20261125/Parents/M_CC_S3_dressed_stone_Occlusion_383dff3a"),
		TEXT("ColorCorrection_20261125/Parents/M_CC_S3_cloth_Occlusion_65db74da"),
		TEXT("ColorCorrection_20261125/Parents/M_CC_S3_brass_Occlusion_77c6ec79") };
	for (const TCHAR* Prop : Props) AddPair(WallFrontFadeReplacements, FString(S3) + Prop, FrontFadeRoot, TEXT("_FrontFade"));
	const TCHAR* Repairs = TEXT("/Game/Environment/Shared/Castle/Architecture/OcclusionRepairs/");
	for (const TCHAR* Prop : { TEXT("Stage1Door/M_Stage1Door_MaskedOcclusion"),
		TEXT("Run_20261112_225554_243970/M_Room1Bookshelf_MaskedOcclusion"), TEXT("Run_20261112_225554_243970/M_GateFrame_MaskedOcclusion") })
		AddPair(WallFrontFadeReplacements, FString(Repairs) + Prop, FrontFadeRoot, TEXT("_FrontFade"));
	// Stage2 Candle_01 / Candle_02 (user request 2026-12-07): the view stays where the candle faces.
	FixedSightCandles = { TEXT("/Game/Maps/Stage2:BP_Candle_C_0"), TEXT("/Game/Maps/Stage2:BP_Candle_C_1") };
}

bool UCatrunLevelFixSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* World = Cast<UWorld>(Outer);
	return World && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

void UCatrunLevelFixSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	FixCandles(InWorld);
	const int32 Mode = CVarCatrunWallDither.GetValueOnGameThread();
	bEnabled = Mode != 0;
	if (!bEnabled) return;
	bFrontFade = Mode != 1;
	LoadReplacementTable();
	if (ParentTable.IsEmpty()) return;
	AppliedFadeStrength = FMath::Clamp(CVarCatrunWallFadeStrength.GetValueOnGameThread(), 0.f, 1.f);
	FixWallControllers(InWorld);
	for (TActorIterator<AActor> It(&InWorld); It; ++It) FixActor(*It);
	SpawnHandle = InWorld.AddOnActorSpawnedHandler(FOnActorSpawned::FDelegate::CreateUObject(this, &UCatrunLevelFixSubsystem::FixActor));
	// A Blueprint may assign its silhouette material again in its own BeginPlay; put ours back.
	InWorld.GetTimerManager().SetTimer(ReapplyTimer, FTimerDelegate::CreateUObject(this, &UCatrunLevelFixSubsystem::Reapply), .5f, true, 0.f);
	UE_LOG(LogCatrunLevelFix, Log, TEXT("%s: %d translucent wall slots now %s."), *MapName(InWorld), Bindings.Num(),
		bFrontFade ? TEXT("front-fade") : TEXT("dither-masked"));
}

void UCatrunLevelFixSubsystem::Deinitialize()
{
	if (UWorld* World = GetWorld())
	{
		World->RemoveOnActorSpawnedHandler(SpawnHandle);
		World->GetTimerManager().ClearTimer(ReapplyTimer);
	}
	Bindings.Reset();
	Cache.Reset();
	ParentTable.Reset();
	ControllerOpaque.Reset();
	Super::Deinitialize();
}

void UCatrunLevelFixSubsystem::LoadReplacementTable()
{
	ParentTable.Reset();
	const UCatrunLevelFixSettings* Settings = GetDefault<UCatrunLevelFixSettings>();
	const EBlendMode Expected = bFrontFade ? BLEND_Translucent : BLEND_Masked;
	for (const auto& Pair : bFrontFade ? Settings->WallFrontFadeReplacements : Settings->WallDitherReplacements)
	{
		UMaterialInterface* Source = Pair.Key.LoadSynchronous();
		UMaterialInterface* Copy = Pair.Value.LoadSynchronous();
		if (Source && Copy && Copy->GetBlendMode() == Expected) ParentTable.Add(Source, Copy);
		else UE_LOG(LogCatrunLevelFix, Warning, TEXT("Wall pair skipped: %s -> %s"), *Pair.Key.ToString(), *Pair.Value.ToString());
	}
}

UMaterialInterface* UCatrunLevelFixSubsystem::GetWallReplacement(UMaterialInterface* Material)
{
	// Translucent walls, plus the dither-masked prop occluders (front-fade table only).
	if (!Material) return nullptr;
	const EBlendMode Blend = Material->GetBlendMode();
	if (Blend != BLEND_Translucent && !(bFrontFade && Blend == BLEND_Masked)) return nullptr;
	if (const TObjectPtr<UMaterialInterface>* Found = Cache.Find(Material)) return *Found;
	// Walk up the parents (MI -> MI -> material) to the first one we have a copy of.
	UMaterialInterface* MaskedParent = nullptr;
	for (UMaterialInterface* Walk = Material; Walk && !MaskedParent; )
	{
		if (const TObjectPtr<UMaterialInterface>* Masked = ParentTable.Find(Walk)) MaskedParent = *Masked;
		const UMaterialInstance* Instance = Cast<UMaterialInstance>(Walk);
		Walk = Instance ? Instance->Parent.Get() : nullptr;
	}
	UMaterialInterface* Result = nullptr;
	if (MaskedParent)
	{
		// Always an instance (also for a bare parent) so the fade strength can be set on it.
		UMaterialInstanceDynamic* Instance = UMaterialInstanceDynamic::Create(MaskedParent, this,
			MakeUniqueObjectName(this, UMaterialInstanceDynamic::StaticClass(), FName(Material->GetName() + TEXT("_WallFix"))));
		if (!Cast<UMaterial>(Material)) Instance->CopyMaterialUniformParameters(Material);
		Instance->SetScalarParameterValue(FadeStrengthParam, AppliedFadeStrength);
		Result = Instance;
	}
	Cache.Add(Material, Result);
	return Result;
}

void UCatrunLevelFixSubsystem::FixActor(AActor* Actor)
{
	if (!Actor || !bEnabled || ParentTable.IsEmpty()) return;
	TInlineComponentArray<UPrimitiveComponent*> Components(Actor);
	for (UPrimitiveComponent* Component : Components) FixComponent(Component);
}

void UCatrunLevelFixSubsystem::FixComponent(UPrimitiveComponent* Component)
{
	if (!Component) return;
	const int32 Num = Component->GetNumMaterials();
	int32 Replaced = 0, AlreadyOurs = 0, ReplacedMasked = 0;
	for (int32 Slot = 0; Slot < Num; ++Slot)
	{
		UMaterialInterface* Current = Component->GetMaterial(Slot);
		if (Current && ControllerOpaque.Contains(Current)) MarkFrontLayer(Component);
		if (Current && Bindings.ContainsByPredicate([&](const FBinding& B) { return B.Component == Component && B.Slot == Slot; }))
		{
			++AlreadyOurs;
			continue;
		}
		UMaterialInterface* Replacement = GetWallReplacement(Current);
		if (!Replacement) continue;
		if (Current->GetBlendMode() == BLEND_Masked) ++ReplacedMasked;
		Component->SetMaterial(Slot, Replacement);
		MarkFrontLayer(Component);
		Bindings.Add({ Component, Slot, Current, Replacement });
		++Replaced;
	}
	// Translucent slots cast no shadow before; a component made only of them keeps casting none.
	// Masked props did cast one: their copies cast it as masked, so leave the component as it was.
	if (Replaced > 0 && ReplacedMasked == 0 && Replaced + AlreadyOurs == Num && !GetDefault<UCatrunLevelFixSettings>()->bReplacedWallsCastShadow)
		Component->SetCastShadow(false);
}

void UCatrunLevelFixSubsystem::Reapply()
{
	const float Strength = FMath::Clamp(CVarCatrunWallFadeStrength.GetValueOnGameThread(), 0.f, 1.f);
	if (Strength != AppliedFadeStrength)
	{
		AppliedFadeStrength = Strength;
		for (const auto& Pair : Cache)
			if (UMaterialInstanceDynamic* Instance = Cast<UMaterialInstanceDynamic>(Pair.Value))
				Instance->SetScalarParameterValue(FadeStrengthParam, Strength);
	}
	for (FBinding& Binding : Bindings)
	{
		UPrimitiveComponent* Component = Binding.Component.Get();
		UMaterialInterface* Replacement = Binding.Replacement.Get();
		if (!Component || !Replacement) continue;
		UMaterialInterface* Current = Component->GetMaterial(Binding.Slot);
		if (Current == Replacement) continue;
		// Something else changed the slot. Swap only if it is a translucent wall material again.
		if (UMaterialInterface* Again = GetWallReplacement(Current))
		{
			Component->SetMaterial(Binding.Slot, Again);
			MarkFrontLayer(Component);
			Binding.Original = Current;
			Binding.Replacement = Again;
		}
	}
}

void UCatrunLevelFixSubsystem::MarkFrontLayer(UPrimitiveComponent* Component) const
{
	// The front-fade copies compare against custom depth: the wall has to be in it.
	if (bFrontFade && !Component->bRenderCustomDepth) Component->SetRenderCustomDepth(true);
}

void UCatrunLevelFixSubsystem::FixWallControllers(UWorld& World)
{
	// Stage3 swaps Opaque <-> Translucent pairs while the cat is behind a wall; its translucent
	// half becomes our copy so a faded wall still reads as one piece. The walls start opaque, so
	// they are found by the opaque half and put into custom depth up front (FixComponent).
	ControllerOpaque.Reset();
	for (TActorIterator<ACatrunWallTransparencyController> It(&World); It; ++It)
		for (FCatrunWallMaterialPair& Pair : It->MaterialPairs)
			if (UMaterialInterface* Replacement = GetWallReplacement(Pair.Translucent))
			{
				Pair.Translucent = Replacement;
				if (Pair.Opaque) ControllerOpaque.Add(Pair.Opaque);
			}
}

void UCatrunLevelFixSubsystem::FixCandles(UWorld& World) const
{
	const TArray<FString>& Fixed = GetDefault<UCatrunLevelFixSettings>()->FixedSightCandles;
	if (Fixed.IsEmpty()) return;
	const FString Map = MapName(World);
	for (TActorIterator<ACatrunCandle> It(&World); It; ++It)
	{
		if (!Fixed.Contains(Map + TEXT(":") + It->GetName())) continue;
		// Half-angle 0: no sweep, and tracking is clamped to the facing direction.
		It->SweepHalfAngleOverride = 0.f;
		UE_LOG(LogCatrunLevelFix, Log, TEXT("%s: view fixed (no sweep, no turn)."), *It->GetName());
	}
}

#if WITH_EDITOR
// A source material whose Opacity Mask pin was unconnected may carry "use constant" on that input; the
// copy keeps it, so the dither node connected later is ignored and the wall never cuts away
// (M_Stage2_Walls_Occlusion). This clears it on every masked copy; save the assets afterwards.
static FAutoConsoleCommand GCatrunFixDitherMaskInputs(
	TEXT("catrun.LevelFix.FixDitherMaskInputs"),
	TEXT("Editor: clear 'use constant' on the Opacity Mask input of the dither-masked wall copies."),
	FConsoleCommandDelegate::CreateLambda([]()
	{
		for (const auto& Pair : GetDefault<UCatrunLevelFixSettings>()->WallDitherReplacements)
		{
			UMaterial* Masked = Cast<UMaterial>(Pair.Value.LoadSynchronous());
			UMaterialEditorOnlyData* Data = Masked ? Masked->GetEditorOnlyData() : nullptr;
			if (!Data || !Data->OpacityMask.UseConstant) continue;
			Masked->Modify();
			Data->OpacityMask.UseConstant = false;
			Masked->PostEditChange();
			Masked->MarkPackageDirty();
			UE_LOG(LogCatrunLevelFix, Display, TEXT("Cleared constant opacity mask: %s"), *Masked->GetPathName());
		}
	}));
#endif

#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunLevelFixDefaultsTest, "Catrun.Rendering.LevelFix.DefaultsResolve",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunLevelFixDefaultsTest::RunTest(const FString&)
{
	const UCatrunLevelFixSettings* Settings = GetDefault<UCatrunLevelFixSettings>();
	TestEqual(TEXT("Wall pairs"), Settings->WallDitherReplacements.Num(), 16);
	// 16 wall parents + 31 dither-masked prop occluders (2026-12-13).
	TestEqual(TEXT("Front fade pairs"), Settings->WallFrontFadeReplacements.Num(), 47);
	for (const auto& Pair : Settings->WallFrontFadeReplacements)
	{
		TestNotNull(*FString::Printf(TEXT("Front fade source %s"), *Pair.Key.ToString()), Pair.Key.LoadSynchronous());
		const UMaterial* Copy = Cast<UMaterial>(Pair.Value.LoadSynchronous());
		TestNotNull(*FString::Printf(TEXT("Front fade %s"), *Pair.Value.ToString()), Copy);
		if (!Copy) continue;
		TestEqual(*FString::Printf(TEXT("%s is translucent"), *Pair.Value.ToString()), (int32)Copy->GetBlendMode(), (int32)BLEND_Translucent);
		TestTrue(*FString::Printf(TEXT("%s writes custom depth"), *Pair.Value.ToString()), Copy->AllowTranslucentCustomDepthWrites != 0);
		TestTrue(*FString::Printf(TEXT("%s writes depth at faded opacity"), *Pair.Value.ToString()), Copy->GetOpacityMaskClipValue() < 0.05f);
	}
	for (const auto& Pair : Settings->WallDitherReplacements)
	{
		UMaterialInterface* Source = Pair.Key.LoadSynchronous();
		UMaterialInterface* Masked = Pair.Value.LoadSynchronous();
		TestNotNull(*FString::Printf(TEXT("Source %s"), *Pair.Key.ToString()), Source);
		TestNotNull(*FString::Printf(TEXT("Masked %s"), *Pair.Value.ToString()), Masked);
		if (Source) TestEqual(*FString::Printf(TEXT("%s is translucent"), *Pair.Key.ToString()), (int32)Source->GetBlendMode(), (int32)BLEND_Translucent);
		if (Masked) TestEqual(*FString::Printf(TEXT("%s is masked"), *Pair.Value.ToString()), (int32)Masked->GetBlendMode(), (int32)BLEND_Masked);
#if WITH_EDITORONLY_DATA
		const UMaterial* MaskedMaterial = Cast<UMaterial>(Masked);
		if (MaskedMaterial && MaskedMaterial->GetEditorOnlyData())
			TestFalse(*FString::Printf(TEXT("%s opacity mask uses the dither node"), *Pair.Value.ToString()), MaskedMaterial->GetEditorOnlyData()->OpacityMask.UseConstant);
#endif
	}
	TestTrue(TEXT("Stage2 Candle_01 fixed"), Settings->FixedSightCandles.Contains(TEXT("/Game/Maps/Stage2:BP_Candle_C_0")));
	TestTrue(TEXT("Stage2 Candle_02 fixed"), Settings->FixedSightCandles.Contains(TEXT("/Game/Maps/Stage2:BP_Candle_C_1")));
	return true;
}
#endif
