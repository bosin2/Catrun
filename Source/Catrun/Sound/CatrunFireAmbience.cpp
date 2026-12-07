#include "Sound/CatrunFireAmbience.h"

#include "Components/AudioComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundAttenuation.h"
#include "Sound/SoundBase.h"
#include "TimerManager.h"
#include "UObject/Package.h"

DEFINE_LOG_CATEGORY_STATIC(LogCatrunFire, Log, All);

namespace
{
	const TCHAR* FireRoot = TEXT("/Game/Audio/Ambience/Fire/");

	TSoftObjectPtr<USoundBase> FireSound(const TCHAR* Name)
	{
		return TSoftObjectPtr<USoundBase>(FSoftObjectPath(FString(FireRoot) + Name + TEXT(".") + Name));
	}

	// 0 at the inner radius, 1 at the end of the falloff.
	float FalloffAlpha(const FCatrunFireKind& K, float Distance)
	{
		return FMath::Clamp((Distance - K.InnerRadius) / FMath::Max(1.f, K.FalloffDistance), 0.f, 1.f);
	}
}

UCatrunFireAmbienceSettings::UCatrunFireAmbienceSettings()
{
	FCatrunFireKind Fireplace;
	Fireplace.Name = TEXT("Fireplace");
	Fireplace.Mesh = TSoftObjectPtr<UStaticMesh>(FSoftObjectPath(TEXT("/Game/Environment/Shared/Castle/Props/Fireplaces/Fireplace/Meshes/SM_Fireplace_Gothic.SM_Fireplace_Gothic")));
	Fireplace.Loops = { FireSound(TEXT("AMB_Fire_Fireplace_Loop")) };
	Fireplace.Volume = 1.f;
	Fireplace.InnerRadius = 150.f;
	Fireplace.FalloffDistance = 1200.f;
	Fireplace.bPops = true;
	Kinds.Add(Fireplace);

	FCatrunFireKind Torch;
	Torch.Name = TEXT("WallTorch");
	Torch.ActorClass = TSoftClassPtr<AActor>(FSoftObjectPath(TEXT("/Game/Environment/Shared/Castle/Effects/Flames/BP_SconceFlame.BP_SconceFlame_C")));
	Torch.bAnchorAtLight = true;
	Torch.Loops = { FireSound(TEXT("AMB_Fire_Torch_Loop")) };
	Torch.Volume = .7f;
	Torch.InnerRadius = 80.f;
	Torch.FalloffDistance = 600.f;
	Torch.MaxAudible = 4;
	Kinds.Add(Torch);

	PopSounds = { FireSound(TEXT("AMB_Fire_Pop_01")), FireSound(TEXT("AMB_Fire_Pop_02")), FireSound(TEXT("AMB_Fire_Pop_03")) };
}

FVector FCatrunFireEmitter::GetLocation() const
{
	const USceneComponent* A = Anchor.Get();
	return A ? A->GetComponentTransform().TransformPosition(LocalOffset) : FVector::ZeroVector;
}

bool UCatrunFireAmbienceSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* World = Cast<UWorld>(Outer);
	return World && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

void UCatrunFireAmbienceSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	const UCatrunFireAmbienceSettings* S = GetDefault<UCatrunFireAmbienceSettings>();
	if (!S->bEnabled) return;

	KindLoops.SetNum(S->Kinds.Num());
	KindClasses.Init(nullptr, S->Kinds.Num());
	KindMeshes.Init(nullptr, S->Kinds.Num());
	int32 Usable = 0;
	for (int32 i = 0; i < S->Kinds.Num(); ++i)
	{
		const FCatrunFireKind& K = S->Kinds[i];
		for (const TSoftObjectPtr<USoundBase>& Soft : K.Loops)
			if (USoundBase* Sound = Soft.LoadSynchronous()) { KindLoops[i].Add(Sound); KeepLoaded.Add(Sound); }
		if (KindLoops[i].IsEmpty())
		{
			UE_LOG(LogCatrunFire, Log, TEXT("Fire kind %s has no loop asset yet; skipped."), *K.Name.ToString());
			continue;
		}
		if (!K.ActorClass.IsNull()) { KindClasses[i] = K.ActorClass.LoadSynchronous(); KeepLoaded.Add(KindClasses[i]); }
		if (!K.Mesh.IsNull()) { KindMeshes[i] = K.Mesh.LoadSynchronous(); KeepLoaded.Add(KindMeshes[i]); }
		Usable += (KindClasses[i] || KindMeshes[i]) ? 1 : 0;
	}
	KeepLoaded.Remove(nullptr);
	if (Usable == 0) return;
	for (const TSoftObjectPtr<USoundBase>& Soft : S->PopSounds)
		if (USoundBase* Sound = Soft.LoadSynchronous()) Pops.Add(Sound);

	// Distance falloff is ours (from the cat); the engine only pans from the camera.
	PanOnly = NewObject<USoundAttenuation>(this);
	PanOnly->Attenuation.bAttenuate = false;
	PanOnly->Attenuation.bSpatialize = true;
	PanOnly->Attenuation.bAttenuateWithLPF = false;
	PanOnly->Attenuation.bEnableOcclusion = false;

	for (TActorIterator<AActor> It(&InWorld); It; ++It) ScanActor(*It);
	SpawnHandle = InWorld.AddOnActorSpawnedHandler(FOnActorSpawned::FDelegate::CreateUObject(this, &UCatrunFireAmbienceSubsystem::ScanActor));
	LastUpdate = InWorld.GetTimeSeconds();
	InWorld.GetTimerManager().SetTimer(UpdateTimer, FTimerDelegate::CreateUObject(this, &UCatrunFireAmbienceSubsystem::Update), S->UpdateInterval, true, 0.f);

	TMap<FName, int32> Counts;
	for (const FCatrunFireEmitter& E : Emitters) ++Counts.FindOrAdd(S->Kinds[E.Kind].Name);
	FString Summary;
	for (const auto& P : Counts) Summary += FString::Printf(TEXT(" %s=%d"), *P.Key.ToString(), P.Value);
	UE_LOG(LogCatrunFire, Log, TEXT("%s: %d fire sounds attached:%s"), *UWorld::RemovePIEPrefix(InWorld.GetOutermost()->GetName()), Emitters.Num(), *Summary);
}

void UCatrunFireAmbienceSubsystem::Deinitialize()
{
	if (UWorld* World = GetWorld())
	{
		World->RemoveOnActorSpawnedHandler(SpawnHandle);
		World->GetTimerManager().ClearTimer(UpdateTimer);
	}
	for (FCatrunFireEmitter& E : Emitters)
		if (E.Audio) E.Audio->Stop();
	Emitters.Reset();
	Scanned.Reset();
	Super::Deinitialize();
}

void UCatrunFireAmbienceSubsystem::ScanActor(AActor* Actor)
{
	if (!Actor || Scanned.Contains(Actor)) return;
	Scanned.Add(Actor);
	const UCatrunFireAmbienceSettings* S = GetDefault<UCatrunFireAmbienceSettings>();
	for (int32 i = 0; i < KindLoops.Num(); ++i)
	{
		if (KindLoops[i].IsEmpty()) continue;
		const FCatrunFireKind& K = S->Kinds[i];
		if (KindClasses[i] && Actor->IsA(KindClasses[i]))
		{
			USceneComponent* Anchor = Actor->GetRootComponent();
			if (K.bAnchorAtLight)
				if (UPointLightComponent* Light = Actor->FindComponentByClass<UPointLightComponent>()) Anchor = Light;
			if (Anchor) AddEmitter(i, Anchor, FVector::ZeroVector);
			return; // one fire per actor
		}
		if (KindMeshes[i])
		{
			TInlineComponentArray<UStaticMeshComponent*> Meshes(Actor);
			for (UStaticMeshComponent* M : Meshes)
			{
				if (M->GetStaticMesh() != KindMeshes[i]) continue;
				// The hearth: horizontal centre of the mesh, MeshHeight above its bottom.
				const FBox Local = KindMeshes[i]->GetBoundingBox();
				const FVector Offset(Local.GetCenter().X, Local.GetCenter().Y, Local.Min.Z + K.MeshHeight / FMath::Max(.01, M->GetComponentScale().Z));
				AddEmitter(i, M, Offset);
			}
		}
	}
}

void UCatrunFireAmbienceSubsystem::AddEmitter(int32 Kind, USceneComponent* Anchor, const FVector& LocalOffset)
{
	const FCatrunFireKind& K = GetDefault<UCatrunFireAmbienceSettings>()->Kinds[Kind];
	const TArray<USoundBase*>& Loops = KindLoops[Kind];
	UAudioComponent* Audio = NewObject<UAudioComponent>(Anchor->GetOwner(), MakeUniqueObjectName(Anchor->GetOwner(), UAudioComponent::StaticClass(), TEXT("CatrunFireAudio")), RF_Transient);
	Audio->bAutoActivate = false;
	Audio->bAutoDestroy = false;
	Audio->bStopWhenOwnerDestroyed = true;
	Audio->SetSound(Loops[FMath::RandRange(0, Loops.Num() - 1)]);
	Audio->AttenuationSettings = PanOnly;
	Audio->SetPitchMultiplier(1.f + FMath::FRandRange(-K.PitchJitter, K.PitchJitter));
	Audio->SetVolumeMultiplier(0.f);
	Audio->SetupAttachment(Anchor);
	Audio->SetRelativeLocation(LocalOffset);
	Audio->RegisterComponent();

	FCatrunFireEmitter& E = Emitters.AddDefaulted_GetRef();
	E.Audio = Audio;
	E.Anchor = Anchor;
	E.LocalOffset = LocalOffset;
	E.Kind = Kind;
}

bool UCatrunFireAmbienceSubsystem::GetListener(FVector& Out, const AActor*& OutPawn) const
{
	// Quarter view: distances are heard from the cat, not from the far-away camera.
	APlayerController* PC = UGameplayStatics::GetPlayerController(GetWorld(), 0);
	if (!PC) return false;
	if (const APawn* Pawn = PC->GetPawn())
	{
		Out = Pawn->GetActorLocation();
		OutPawn = Pawn;
		return true;
	}
	FRotator Unused;
	PC->GetPlayerViewPoint(Out, Unused);
	OutPawn = nullptr;
	return true;
}

int32 UCatrunFireAmbienceSubsystem::GetActiveCount() const
{
	int32 N = 0;
	for (const FCatrunFireEmitter& E : Emitters) N += E.bActive ? 1 : 0;
	return N;
}

void UCatrunFireAmbienceSubsystem::Update()
{
	UWorld* World = GetWorld();
	if (!World) return;
	const UCatrunFireAmbienceSettings* S = GetDefault<UCatrunFireAmbienceSettings>();
	const double Now = World->GetTimeSeconds();
	const float Dt = float(Now - LastUpdate);
	LastUpdate = Now;
	const float Blend = S->SmoothSeconds > 0.f ? 1.f - FMath::Exp(-Dt / S->SmoothSeconds) : 1.f;

	FVector Listener;
	const AActor* Pawn = nullptr;
	if (!GetListener(Listener, Pawn)) return;

	// Which fires should sound: in range, and the nearest MaxAudible of each kind.
	TArray<TPair<float, int32>> InRange;
	TBitArray<> Want(false, Emitters.Num());
	for (int32 Kind = 0; Kind < KindLoops.Num(); ++Kind)
	{
		const FCatrunFireKind& K = S->Kinds[Kind];
		InRange.Reset();
		for (int32 i = 0; i < Emitters.Num(); ++i)
		{
			const FCatrunFireEmitter& E = Emitters[i];
			if (E.Kind != Kind || !E.Anchor.IsValid() || !E.Audio) continue;
			const float D = FVector::Dist(E.GetLocation(), Listener);
			if (D < K.InnerRadius + K.FalloffDistance) InRange.Emplace(D, i);
		}
		InRange.Sort([](const TPair<float, int32>& A, const TPair<float, int32>& B) { return A.Key < B.Key; });
		const int32 Count = K.MaxAudible > 0 ? FMath::Min(K.MaxAudible, InRange.Num()) : InRange.Num();
		for (int32 n = 0; n < Count; ++n) Want[InRange[n].Value] = true;
	}

	FCollisionQueryParams Query(SCENE_QUERY_STAT(CatrunFireOcclusion), false);
	if (Pawn) Query.AddIgnoredActor(Pawn);
	const FVector Ear = Listener + FVector(0, 0, 30);
	for (int32 i = 0; i < Emitters.Num(); ++i)
	{
		FCatrunFireEmitter& E = Emitters[i];
		if (!E.Audio) continue;
		const FCatrunFireKind& K = S->Kinds[E.Kind];
		if (!Want[i])
		{
			if (E.bActive)
			{
				E.Audio->FadeOut(S->FadeSeconds, 0.f);
				E.bActive = false;
			}
			continue;
		}

		const FVector At = E.GetLocation();
		const float Alpha = FalloffAlpha(K, FVector::Dist(At, Listener));
		float TargetGain = 1.f - Alpha;
		float TargetHz = S->NearLowPassHz * FMath::Pow(S->FarLowPassHz / S->NearLowPassHz, Alpha);
		FCollisionQueryParams Q = Query;
		Q.AddIgnoredActor(E.Anchor->GetOwner());
		if (World->LineTraceTestByChannel(Ear, At, ECC_Visibility, Q))
		{
			TargetGain *= S->OccludedVolume;
			TargetHz = FMath::Min(TargetHz, S->OccludedLowPassHz);
		}

		if (!E.bActive)
		{
			// Start where it would be now (no glide from silence) at a random point of the loop.
			E.Gain = TargetGain;
			E.LowPassHz = TargetHz;
			E.Audio->SetVolumeMultiplier(K.Volume * E.Gain);
			E.Audio->SetLowPassFilterEnabled(true);
			E.Audio->SetLowPassFilterFrequency(E.LowPassHz);
			const USoundBase* Sound = E.Audio->Sound;
			const float Length = Sound ? Sound->Duration : 0.f;
			E.Audio->FadeIn(S->FadeSeconds, 1.f, Length > 1.f ? FMath::FRandRange(0.f, Length * .95f) : 0.f);
			E.bActive = true;
			E.NextPopTime = Now + FMath::FRandRange(S->PopIntervalMin, S->PopIntervalMax);
			continue;
		}

		E.Gain = FMath::Lerp(E.Gain, TargetGain, Blend);
		// Glide the cutoff in log space so it sounds even.
		E.LowPassHz = FMath::Exp(FMath::Lerp(FMath::Loge(E.LowPassHz), FMath::Loge(TargetHz), Blend));
		E.Audio->SetVolumeMultiplier(K.Volume * E.Gain);
		E.Audio->SetLowPassFilterFrequency(E.LowPassHz);

		if (K.bPops && Pops.Num() > 0 && Now >= E.NextPopTime)
		{
			PlayPop(E);
			E.NextPopTime = Now + FMath::FRandRange(S->PopIntervalMin, FMath::Max(S->PopIntervalMin, S->PopIntervalMax));
		}
	}
}

void UCatrunFireAmbienceSubsystem::PlayPop(const FCatrunFireEmitter& E)
{
	const UCatrunFireAmbienceSettings* S = GetDefault<UCatrunFireAmbienceSettings>();
	const float Volume = S->PopVolume * S->Kinds[E.Kind].Volume * E.Gain * FMath::FRandRange(.6f, 1.f);
	if (Volume < .01f) return;
	USoundBase* Pop = Pops[FMath::RandRange(0, Pops.Num() - 1)];
	if (UAudioComponent* A = UGameplayStatics::SpawnSoundAtLocation(this, Pop, E.GetLocation(), FRotator::ZeroRotator,
		Volume, FMath::FRandRange(.9f, 1.12f), 0.f, PanOnly))
	{
		A->SetLowPassFilterEnabled(true);
		A->SetLowPassFilterFrequency(E.LowPassHz);
	}
}
