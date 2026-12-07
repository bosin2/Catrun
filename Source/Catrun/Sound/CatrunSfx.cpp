#include "Sound/CatrunSfx.h"

#include "Components/AudioComponent.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "Sound/SoundGridManager.h"
#include "TimerManager.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundBase.h"

namespace
{
	TSoftObjectPtr<USoundBase> E2(const TCHAR* Name)
	{
		// ElevenLabs set: E1 (2026-12-06, cut to the animations) + feedback fixes 2026-12-07 (clean cat paws, darker armor,
		// longer mark apply). Imported by Scripts/CatAudioDirector/import_sfx_r1.py with CATRUN_SFX_SET=E2.
		return TSoftObjectPtr<USoundBase>(FSoftObjectPath(FString::Printf(TEXT("/Game/Audio/SFX/E2/%s.%s"), Name, Name)));
	}

	FCatrunSfxEntry Entry(std::initializer_list<const TCHAR*> Names, float Volume = 1.f, float Jitter = 0.f, float Delay = 0.f)
	{
		FCatrunSfxEntry E;
		for (const TCHAR* Name : Names) E.Sounds.Add(E2(Name));
		E.Volume = Volume;
		E.PitchJitter = Jitter;
		E.Delay = Delay;
		return E;
	}

	FCatrunAnimSoundCue Cue(float Time, ECatrunSfx Sound, float Volume = 1.f)
	{
		FCatrunAnimSoundCue C;
		C.Time = Time; C.Sound = Sound; C.Volume = Volume;
		return C;
	}

	TMap<ECatrunSfx, int32> GLastPick;
}

UCatrunSfxSettings::UCatrunSfxSettings()
{
	// Delays line the sound up with the clip that plays with the event (measured 2026-12-06, see
	// Saved/CatAudioDirector/AnimSync): bell take scored against the bell bone hits; basket rustle peaks on the
	// cloth / landing; door creak already starts on the grip so it has none.
	// The user's own six paw steps (SW_SFX_CatStep_01~06, 2026-12-07); played in turn with a little pitch jitter.
	// Cinematics play the same set from paw contacts (UCatrunCinematicFootsteps). The old SFX_Cat_Footstep_01~04 are unused.
	Entries.Add(ECatrunSfx::CatFootstep, Entry({TEXT("SFX_Cat_Step_01"), TEXT("SFX_Cat_Step_02"), TEXT("SFX_Cat_Step_03"),
		TEXT("SFX_Cat_Step_04"), TEXT("SFX_Cat_Step_05"), TEXT("SFX_Cat_Step_06")}, 1.f, .04f));
	// Not played by code: BP_CatActions already plays the bell (S_CatBell_Test), the user keeps that one (2026-12-07).
	Entries.Add(ECatrunSfx::CatBell, Entry({TEXT("SFX_Cat_Bell_Shake")}, 1.f, 0.f, .205f));
	Entries.Add(ECatrunSfx::BasketEnter, Entry({TEXT("SFX_Basket_Enter")}, 1.f, .03f, .85f));
	Entries.Add(ECatrunSfx::BasketExit, Entry({TEXT("SFX_Basket_Exit")}, 1.f, .03f, .75f));
	Entries.Add(ECatrunSfx::ArmorFootstepHeavy, Entry({TEXT("SFX_Armor_Footstep_01"), TEXT("SFX_Armor_Footstep_02"), TEXT("SFX_Armor_Footstep_03"), TEXT("SFX_Armor_Footstep_04")}, 1.f, .04f));
	Entries[ECatrunSfx::ArmorFootstepHeavy].bCullOutOfEarshot = true;
	Entries.Add(ECatrunSfx::ArmorFootstepLight, Entry({TEXT("SFX_Armor_Footstep_01"), TEXT("SFX_Armor_Footstep_02"), TEXT("SFX_Armor_Footstep_03"), TEXT("SFX_Armor_Footstep_04")}, .7f, .04f));
	Entries[ECatrunSfx::ArmorFootstepLight].bCullOutOfEarshot = true;
	Entries.Add(ECatrunSfx::ArmorMove, Entry({TEXT("SFX_Armor_Move_01"), TEXT("SFX_Armor_Move_02"), TEXT("SFX_Armor_Move_03"), TEXT("SFX_Armor_Move_04")}, 1.f, .04f));
	Entries[ECatrunSfx::ArmorMove].bCullOutOfEarshot = true;
	// Turn on the spot: one low calm plate shift (2026-12-07, the rattly clanks were too busy here).
	Entries.Add(ECatrunSfx::ArmorTurn, Entry({TEXT("SFX_Armor_Turn_01"), TEXT("SFX_Armor_Turn_02")}, 1.f, .03f));
	Entries[ECatrunSfx::ArmorTurn].bCullOutOfEarshot = true;
	Entries.Add(ECatrunSfx::ArmorGrab, Entry({TEXT("SFX_Armor_Grab")}));
	Entries.Add(ECatrunSfx::MarkApply, Entry({TEXT("SFX_Mark_Apply")}));
	Entries.Add(ECatrunSfx::MarkRemove, Entry({TEXT("SFX_Mark_Remove")}));
	Entries.Add(ECatrunSfx::DoorOpen, Entry({TEXT("SFX_Door_Open")}, .25f, .03f)); // a quarter: halved twice on request (2026-12-07)
	Entries[ECatrunSfx::DoorOpen].bCullOutOfEarshot = true; // only armors open doors
	Entries.Add(ECatrunSfx::StatuePushLoop, Entry({TEXT("SFX_Statue_Push_Loop")}));
	Entries.Add(ECatrunSfx::StatueLock, Entry({TEXT("SFX_Statue_Lock")}));
	Entries.Add(ECatrunSfx::PortcullisLowerLoop, Entry({TEXT("SFX_Portcullis_Lower_Loop")}));
	Entries.Add(ECatrunSfx::PortcullisStop, Entry({TEXT("SFX_Portcullis_Stop")}));
	Entries.Add(ECatrunSfx::ChainPull, Entry({TEXT("SFX_Chain_Pull")}, 1.f, .03f));
	Entries.Add(ECatrunSfx::LockRelease, Entry({TEXT("SFX_Lock_Release")}, 1.f, .03f));
	Entries.Add(ECatrunSfx::FinalGateLoop, Entry({TEXT("SFX_FinalGate_Move_Loop")}));
	Entries.Add(ECatrunSfx::FinalGateStop, Entry({TEXT("SFX_FinalGate_Stop")}));
	Entries.Add(ECatrunSfx::PortalDepart, Entry({TEXT("SFX_Portal_Depart")}));
	Entries.Add(ECatrunSfx::PortalArrive, Entry({TEXT("SFX_Portal_Arrive")}));
	Entries.Add(ECatrunSfx::PortalHumLoop, Entry({TEXT("SFX_Portal_Hum_Loop")}));
	Entries.Add(ECatrunSfx::PortalEnter, Entry({TEXT("SFX_Portal_Enter")}));
	Entries.Add(ECatrunSfx::PortalClose, Entry({TEXT("SFX_Portal_Close")}));
	Entries.Add(ECatrunSfx::DoorSlam, Entry({TEXT("SFX_Door_Slam")}));
	Entries.Add(ECatrunSfx::ArmorCrouch, Entry({TEXT("SFX_Armor_Crouch")}));
	Entries.Add(ECatrunSfx::ArmorLift, Entry({TEXT("SFX_Armor_Lift")}));
	Entries.Add(ECatrunSfx::UISelect, Entry({TEXT("SFX_UI_Select")}));
	Entries.Add(ECatrunSfx::UIConfirm, Entry({TEXT("SFX_UI_Confirm")}));
	Entries.Add(ECatrunSfx::UICancel, Entry({TEXT("SFX_UI_Cancel")}));
	Entries.Add(ECatrunSfx::UIInvalid, Entry({TEXT("SFX_UI_Invalid")}));

	// Portal cinematics (keys read from the sequences used by the Stage1 / Stage2 maps, 2026-12-07).
	// Departure: portal revealed as the door opens (1.2 s), cat walks up to it (2.6-9.4), paw touches the surface
	// (12.6, light spike), jumps in at 17.15 (light flash), fade out 17.27-17.67. Cue times = event - the sound's pop.
	PortalDepartureScore.SequenceName = TEXT("LS_Stage1_PortalExit");
	PortalDepartureScore.Length = 18.2f;
	PortalDepartureScore.HumEnvelope = {{1.f, 0.f}, {3.f, .3f}, {9.4f, .75f}, {12.4f, .75f}, {12.6f, 1.f}, {13.2f, .8f},
		{16.f, .85f}, {17.1f, 1.f}, {17.6f, 0.f}};
	// The double doors swing shut behind the cat and hit the frame at 0.733 s; SFX_Door_Slam's impact is 0.11 s in.
	PortalDepartureScore.Cues = {Cue(.62f, ECatrunSfx::DoorSlam), Cue(12.55f, ECatrunSfx::PortalDepart, .6f), Cue(17.105f, ECatrunSfx::PortalEnter)};
	// Arrival: portal open from the first frame, cat shoots out at 0.93 s, portal flashes shut at 4.13 (hidden 4.2).
	PortalArrivalScore.SequenceName = TEXT("LS_Stage2_PortalArrival");
	PortalArrivalScore.Length = 10.07f;
	PortalArrivalScore.HumEnvelope = {{0.f, 0.f}, {.3f, .6f}, {3.9f, .6f}, {4.13f, .15f}, {4.3f, 0.f}};
	PortalArrivalScore.Cues = {Cue(.89f, ECatrunSfx::PortalArrive), Cue(3.965f, ECatrunSfx::PortalClose, .9f)};

	// Foot contacts (lowest foot bone) of A_Armor_Run / A_Armor_Walk.
	ArmorRunStepTimes = {.233f, .633f};
	ArmorRunCycle = .8f;
	ArmorWalkStepTimes = {.333f, .933f};
	ArmorWalkCycle = 1.2f;
	// Sound react: one big settle at 1.03 s, two small ones later. Turn: plates shift, then two foot plants.
	// Turns kept quiet (2026-12-07 feedback: too busy): one soft shift and two light plants.
	// Same dull weight-shift thumps as the turn: the old plate clanks (ArmorMove) still read as harsh (2026-12-07).
	ArmorReactCues = {Cue(1.033f, ECatrunSfx::ArmorTurn, .8f), Cue(2.267f, ECatrunSfx::ArmorTurn, .45f), Cue(2.867f, ECatrunSfx::ArmorTurn, .45f)};
	// Crouch (sound 0.3-1.2 s, heavy settle at its end) covers the bend 0.8-1.7 s; Lift (0.2-1.7 s, settle 1.55 s)
	// starts with the visible rise (~3.3 s) and settles as the body straightens (4.65 s).
	ArmorPickupCues = {Cue(.5f, ECatrunSfx::ArmorCrouch), Cue(3.1f, ECatrunSfx::ArmorLift)};
	ArmorTurnCues = {Cue(.3f, ECatrunSfx::ArmorTurn, .7f), Cue(1.f, ECatrunSfx::ArmorFootstepLight, .55f), Cue(1.933f, ECatrunSfx::ArmorFootstepLight, .55f)};
}

float UCatrunSfxLibrary::EarshotScale(const UObject* WorldContext, const FVector& Location)
{
	const UCatrunSfxSettings* S = GetDefault<UCatrunSfxSettings>();
	const APawn* Player = UGameplayStatics::GetPlayerPawn(WorldContext, 0);
	if (!Player) return 1.f;
	const float Max = S->EarshotDistance;
	float Distance = -1.f;
	if (const ASoundGridManager* Grid = ASoundGridManager::Get(WorldContext))
		Distance = Grid->GetListenerPathDistance(Player->GetActorLocation(), Location, Max);
	if (Distance < 0.f) Distance = FVector::Dist(Player->GetActorLocation(), Location); // no grid here: straight line
	if (Distance >= Max) return 0.f;
	const float FadeFrom = Max * S->EarshotFadeStart;
	return Distance <= FadeFrom ? 1.f : 1.f - FMath::SmoothStep(FadeFrom, Max, Distance);
}

bool UCatrunSfxLibrary::CanPlay(const UObject* WorldContext)
{
	const UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	return World && World->IsGameWorld() && !World->bIsTearingDown && GetDefault<UCatrunSfxSettings>()->bEnabled;
}

USoundBase* UCatrunSfxLibrary::PickSound(ECatrunSfx Id, float& OutVolume, float& OutPitch)
{
	float Delay = 0.f;
	return PickSound(Id, OutVolume, OutPitch, Delay);
}

USoundBase* UCatrunSfxLibrary::PickSound(ECatrunSfx Id, float& OutVolume, float& OutPitch, float& OutDelay)
{
	const UCatrunSfxSettings* S = GetDefault<UCatrunSfxSettings>();
	const FCatrunSfxEntry* E = S->Entries.Find(Id);
	if (!S->bEnabled || !E || E->Sounds.IsEmpty()) return nullptr;
	const int32 Count = E->Sounds.Num();
	int32 Index = FMath::RandRange(0, Count - 1);
	if (int32* Last = GLastPick.Find(Id); Last && Count > 1 && Index == *Last)
		Index = (Index + FMath::RandRange(1, Count - 1)) % Count;
	GLastPick.Add(Id, Index);
	OutVolume = E->Volume;
	OutDelay = E->Delay;
	OutPitch = E->PitchJitter > 0.f ? FMath::FRandRange(1.f - E->PitchJitter, 1.f + E->PitchJitter) : 1.f;
	return E->Sounds[Index].LoadSynchronous();
}

void UCatrunSfxLibrary::PlaySfx(const UObject* WorldContext, ECatrunSfx Id, FVector Location, float VolumeScale, float PitchScale, float AnimRate)
{
	if (!CanPlay(WorldContext)) return;
	float Earshot = 1.f;
	if (const FCatrunSfxEntry* E = GetDefault<UCatrunSfxSettings>()->Entries.Find(Id); E && E->bCullOutOfEarshot)
	{
		Earshot = EarshotScale(WorldContext, Location);
		if (Earshot <= 0.f) return;
	}
	float Volume = 1.f, Pitch = 1.f, Delay = 0.f;
	USoundBase* Sound = PickSound(Id, Volume, Pitch, Delay);
	if (!Sound) return;
	Volume *= VolumeScale * Earshot;
	Pitch *= PitchScale;
	Delay /= FMath::Max(AnimRate, .01f);
	if (Delay <= .005f)
	{
		UGameplayStatics::PlaySoundAtLocation(WorldContext, Sound, Location, Volume, Pitch, FMath::Max(0.f, -Delay));
		return;
	}
	UWorld* World = WorldContext->GetWorld();
	const TWeakObjectPtr<USoundBase> WeakSound(Sound);
	FTimerHandle Handle;
	World->GetTimerManager().SetTimer(Handle, FTimerDelegate::CreateWeakLambda(World, [World, WeakSound, Location, Volume, Pitch]
	{
		if (USoundBase* Loaded = WeakSound.Get(); Loaded && CanPlay(World))
			UGameplayStatics::PlaySoundAtLocation(World, Loaded, Location, Volume, Pitch);
	}), Delay, false);
}

void UCatrunSfxLibrary::PlaySfx2D(const UObject* WorldContext, ECatrunSfx Id, float VolumeScale)
{
	if (!CanPlay(WorldContext)) return;
	float Volume = 1.f, Pitch = 1.f;
	if (USoundBase* Sound = PickSound(Id, Volume, Pitch))
		UGameplayStatics::PlaySound2D(WorldContext, Sound, Volume * VolumeScale, Pitch);
}

UAudioComponent* UCatrunSfxLibrary::StartLoop(ECatrunSfx Id, USceneComponent* AttachTo)
{
	if (!AttachTo || !CanPlay(AttachTo)) return nullptr;
	float Volume = 1.f, Pitch = 1.f;
	USoundBase* Sound = PickSound(Id, Volume, Pitch);
	if (!Sound) return nullptr;
	UAudioComponent* Audio = UGameplayStatics::SpawnSoundAttached(Sound, AttachTo, NAME_None, FVector::ZeroVector,
		EAttachLocation::KeepRelativeOffset, false, Volume, Pitch, 0.f, nullptr, nullptr, false);
	if (Audio) Audio->FadeIn(GetDefault<UCatrunSfxSettings>()->LoopFadeSeconds, 1.f);
	return Audio;
}

UAudioComponent* UCatrunSfxLibrary::StartLoopAt(const UObject* WorldContext, ECatrunSfx Id, FVector Location)
{
	if (!CanPlay(WorldContext)) return nullptr;
	float Volume = 1.f, Pitch = 1.f;
	USoundBase* Sound = PickSound(Id, Volume, Pitch);
	if (!Sound) return nullptr;
	UAudioComponent* Audio = UGameplayStatics::SpawnSoundAtLocation(WorldContext, Sound, Location, FRotator::ZeroRotator,
		Volume, Pitch, 0.f, nullptr, nullptr, false);
	if (Audio) Audio->FadeIn(GetDefault<UCatrunSfxSettings>()->LoopFadeSeconds, 1.f);
	return Audio;
}

void UCatrunSfxLibrary::StopLoop(TWeakObjectPtr<UAudioComponent>& Loop)
{
	if (UAudioComponent* Audio = Loop.Get())
	{
		Audio->bAutoDestroy = true; // released once the fade ends
		Audio->FadeOut(GetDefault<UCatrunSfxSettings>()->LoopFadeSeconds, 0.f);
	}
	Loop.Reset();
}
