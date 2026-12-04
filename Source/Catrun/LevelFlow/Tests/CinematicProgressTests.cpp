#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "LevelFlow/CatrunLevelFlow.h"
#include "LevelFlow/CatrunProgressSave.h"
#include "CatrunCheckpointTestBackend.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "Kismet/GameplayStatics.h"

namespace
{
UCatrunFlowSession* NewCinematicSession(FCheckpointBackend& Backend)
{
    auto* Session = NewObject<UCatrunFlowSession>(NewObject<UGameInstance>());
    Session->SetSaveBackendForTest(&Backend, FSimpleDelegate::CreateLambda([&Backend] { Backend.Drain(); }));
    return Session;
}

FString CinematicStagePackage(FName StageId)
{
    for (const auto& Stage : GetDefault<UCatrunLevelFlowSettings>()->Stages)
        if (Stage.StageId == StageId) return Stage.Map.ToSoftObjectPath().GetLongPackageName();
    return FString();
}

void BeginCinematicTestStage(UCatrunFlowSession& Session, FName StageId, ECatrunProgressArrival Arrival = ECatrunProgressArrival::Resume)
{
    const FString Package = CinematicStagePackage(StageId);
    check(!Package.IsEmpty());
    Session.AcceptTravel(Package, true, true, ECatrunArrivalRestart::Clear, 0, 0.f, Arrival);
    Session.Arrive(Package);
}
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunCinematicMigrationTest, "Catrun.LevelFlow.CinematicHistoryMigratesLegacySchemas", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunCinematicMigrationTest::RunTest(const FString&)
{
    for (int32 Version = 1; Version <= 4; ++Version)
    {
        FCheckpointBackend Backend;
        auto* Legacy = NewObject<UCatrunProgressSave>();
        Legacy->SchemaVersion = Version;
        Legacy->StageId = TEXT("Stage1");
        Legacy->HighestUnlockedStageId = Version >= 3 ? FName(TEXT("Stage2")) : NAME_None;
        Legacy->bTutorialOnboardingCompleted = Version >= 2;
        if (Version >= 4) { Legacy->Stage1RemainingMs = 321000; Legacy->Stage2RemainingMs = 765000; Legacy->Stage2SolvedMask = 5; }
        TestTrue(TEXT("Legacy slot serializes"), UGameplayStatics::SaveGameToMemory(Legacy, Backend.Bytes));
        TestNotNull(TEXT("Legacy bytes remain accepted by the strict reader"), UCatrunProgressSave::Decode(Backend.Bytes));
        auto* Session = NewCinematicSession(Backend);
        TestFalse(TEXT("Legacy slots never invent a watched opening"), Session->CanSkipOpening());
        TestFalse(TEXT("Legacy slots never invent a watched ending"), Session->CanSkipEnding(ECatrunEnding::Leave));
        TestTrue(TEXT("Completed opening can upgrade an existing valid slot"), Session->MarkOpeningSeen());
        Backend.Drain();
        const auto* Saved = Session->LoadSavedProgress();
        if (!TestNotNull(TEXT("Upgraded slot decodes"), Saved)) return false;
        TestEqual(TEXT("Metadata write uses the current schema"), Saved->SchemaVersion, UCatrunProgressSave::CurrentSchemaVersion);
        TestEqual(TEXT("Continue stage is preserved"), Saved->StageId, Legacy->StageId);
        TestEqual(TEXT("Chapter progress is preserved"), Saved->HighestUnlockedStageId, Legacy->HighestUnlockedStageId);
        TestEqual(TEXT("Stage1 clock is not refilled by watching"), Saved->Stage1RemainingMs, Legacy->Stage1RemainingMs);
        TestEqual(TEXT("Legacy Stage2 time is not rewritten by a metadata-only operation"), Saved->Stage2RemainingMs, Legacy->Stage2RemainingMs);
        TestEqual(TEXT("Legacy Stage2 puzzle bytes are retained until normal checkpoint policy runs"), Saved->Stage2SolvedMask, Legacy->Stage2SolvedMask);
        TestEqual(TEXT("Onboarding semantics are preserved"), Saved->HasCompletedOnboarding(), Legacy->HasCompletedOnboarding());
        TestTrue(TEXT("Only the completed opening becomes skippable after reload"), NewCinematicSession(Backend)->CanSkipOpening());
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunCinematicProfileOnlyTest, "Catrun.LevelFlow.FirstOpeningWatchDoesNotCreateContinueProgress", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunCinematicProfileOnlyTest::RunTest(const FString&)
{
    const auto Init = UWorld::InitializationValues().AllowAudioPlayback(false).CreatePhysicsScene(false).CreateNavigation(false).CreateAISystem(false);
    UWorld* World = UWorld::CreateWorld(EWorldType::Game, false, NAME_None, nullptr, true, ERHIFeatureLevel::Num, &Init);
    GEngine->CreateNewWorldContext(EWorldType::Game).SetCurrentWorld(World);
    auto* Instance = NewObject<UGameInstance>(); World->SetGameInstance(Instance); Instance->Init();
    FCheckpointBackend Backend; Backend.bExists = false;
    auto* Session = Instance->GetSubsystem<UCatrunFlowSession>(); Session->SetSaveBackendForTest(&Backend);
    TestFalse(TEXT("First opening cannot be skipped"), Session->CanSkipOpening());
    TestTrue(TEXT("Playback completion can be saved without arriving at a playable stage"), Session->MarkOpeningSeen());
    TestTrue(TEXT("Duplicate completion is accepted while the first write is pending"), Session->MarkOpeningSeen());
    Backend.Drain();
    TestEqual(TEXT("Duplicate completion does not add another write"), Backend.Writes, 1);
    const auto* Saved = Session->LoadSavedProgress();
    TestTrue(TEXT("Fresh-menu watch creates only a cinematic profile"), Saved && Saved->IsCinematicProfileOnly());
    TestTrue(TEXT("No continue stage is invented"), Session->GetContinueStageId().IsNone());
    TestEqual(TEXT("No chapter is unlocked"), Session->GetHighestUnlockedStageIndex(), INDEX_NONE);
    TestFalse(TEXT("The actual menu Continue query remains disabled"), UCatrunLevelFlowLibrary::HasContinueGame(World));
    for (const auto& Chapter : UCatrunLevelFlowLibrary::GetChapters(World)) TestFalse(TEXT("Every chapter card remains locked"), Chapter.bUnlocked);
    auto* Reloaded = NewCinematicSession(Backend);
    TestTrue(TEXT("A later session can skip the watched opening"), Reloaded->CanSkipOpening());
    TestTrue(TEXT("Reload still has no continue stage"), Reloaded->GetContinueStageId().IsNone());
    TestEqual(TEXT("Reload still has no unlocked chapter"), Reloaded->GetHighestUnlockedStageIndex(), INDEX_NONE);
    const int32 Written = Backend.Writes;
    TestTrue(TEXT("Already durable completion is idempotent"), Reloaded->MarkOpeningSeen());
    TestEqual(TEXT("Already durable completion does not touch storage"), Backend.Writes, Written);
    Instance->Shutdown(); World->SetGameInstance(nullptr);
    GEngine->DestroyWorldContext(World); World->DestroyWorld(false);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunCinematicEndingPolicyTest, "Catrun.LevelFlow.EndingSkipRequiresThatEndingToHaveBeenWatched", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunCinematicEndingPolicyTest::RunTest(const FString&)
{
    FCheckpointBackend Backend; Backend.bExists = false;
    auto* Session = NewCinematicSession(Backend);
    TestFalse(TEXT("First ending A cannot be skipped"), Session->CanSkipEnding(ECatrunEnding::Leave));
    TestFalse(TEXT("First ending B cannot be skipped"), Session->CanSkipEnding(ECatrunEnding::Stay));
    TestTrue(TEXT("Ending A completion is accepted"), Session->MarkEndingSeen(ECatrunEnding::Leave));
    Backend.Drain();
    Session = NewCinematicSession(Backend);
    TestTrue(TEXT("Watched A can be skipped after reload"), Session->CanSkipEnding(ECatrunEnding::Leave));
    TestFalse(TEXT("Watching A does not unlock B skip"), Session->CanSkipEnding(ECatrunEnding::Stay));
    TestFalse(TEXT("Watching an ending does not invent an opening watch"), Session->CanSkipOpening());
    for (ECatrunEnding Invalid : {static_cast<ECatrunEnding>(0), static_cast<ECatrunEnding>(3), static_cast<ECatrunEnding>(255)})
    {
        TestFalse(TEXT("Unknown endings cannot be skipped"), Session->CanSkipEnding(Invalid));
        TestFalse(TEXT("Unknown endings cannot be recorded"), Session->MarkEndingSeen(Invalid));
    }
    TestTrue(TEXT("Ending B completion is independent"), Session->MarkEndingSeen(ECatrunEnding::Stay));
    Backend.Drain();
    const auto* Saved = Session->LoadSavedProgress();
    TestTrue(TEXT("Both known ending bits survive"), Saved && Saved->EndingsSeen == 3);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunCinematicNewRunTest, "Catrun.LevelFlow.CinematicHistorySurvivesQueuedNewGameAndStageReset", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunCinematicNewRunTest::RunTest(const FString&)
{
    FCheckpointBackend Backend; Backend.bExists = false;
    auto* Session = NewCinematicSession(Backend);
    BeginCinematicTestStage(*Session, TEXT("Stage2"));
    Session->SaveCurrentCheckpoint(CinematicStagePackage(TEXT("Stage2")));
    Session->MarkEndingSeen(ECatrunEnding::Leave);
    Session->MarkOpeningSeen();
    // A new-run checkpoint may be queued before the preceding cinematic writes finish.
    BeginCinematicTestStage(*Session, TEXT("Tutorial"), ECatrunProgressArrival::NewRun);
    Session->SaveCurrentCheckpoint(CinematicStagePackage(TEXT("Tutorial")));
    Backend.Drain();
    const auto* Saved = Session->LoadSavedProgress();
    if (!TestNotNull(TEXT("Queued writes produce a valid final slot"), Saved)) return false;
    TestEqual(TEXT("New game owns the new continue stage"), Saved->StageId, FName(TEXT("Tutorial")));
    TestEqual(TEXT("Previously reached chapter remains unlocked"), Saved->HighestUnlockedStageId, FName(TEXT("Stage2")));
    TestTrue(TEXT("New game preserves opening and ending history"), Saved->bOpeningSeen && Saved->EndingsSeen == 1);
    TestFalse(TEXT("New-game onboarding choice remains authoritative"), Saved->HasCompletedOnboarding());
    BeginCinematicTestStage(*Session, TEXT("Stage1"), ECatrunProgressArrival::ResetStage);
    Session->SaveCurrentCheckpoint(CinematicStagePackage(TEXT("Stage1")));
    Backend.Drain();
    auto* Reloaded = NewCinematicSession(Backend);
    TestTrue(TEXT("Stage reset preserves opening skip"), Reloaded->CanSkipOpening());
    TestTrue(TEXT("Stage reset preserves watched ending skip"), Reloaded->CanSkipEnding(ECatrunEnding::Leave));
    TestFalse(TEXT("Stage reset does not unlock an unseen ending"), Reloaded->CanSkipEnding(ECatrunEnding::Stay));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunCinematicClockIsolationTest, "Catrun.LevelFlow.CinematicSaveDoesNotConsumeFailedClockMutation", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunCinematicClockIsolationTest::RunTest(const FString&)
{
    FCheckpointBackend Backend;
    auto* Seed = NewObject<UCatrunProgressSave>(); Seed->SchemaVersion = 4; Seed->StageId = TEXT("Stage1"); Seed->Stage1RemainingMs = 500000;
    UGameplayStatics::SaveGameToMemory(Seed, Backend.Bytes);
    Backend.WriteResults = {false, true, true}; // checkpoint fails, rollback succeeds, profile write succeeds
    AddExpectedError(TEXT("Checkpoint write failed; prior bytes restored."), EAutomationExpectedErrorFlags::Contains, 1);
    auto* Session = NewCinematicSession(Backend);
    BeginCinematicTestStage(*Session, TEXT("Stage1"));
    Session->AdvanceClock(20.f);
    Session->SaveCurrentCheckpoint(CinematicStagePackage(TEXT("Stage1")));
    Session->MarkOpeningSeen();
    Backend.Drain();
    const auto* ProfileSaved = Session->LoadSavedProgress();
    if (!TestNotNull(TEXT("Cinematic write remains valid after checkpoint rollback"), ProfileSaved)) return false;
    TestTrue(TEXT("Cinematic history commits independently"), ProfileSaved->bOpeningSeen);
    TestEqual(TEXT("Saving the profile does not hide the failed clock checkpoint"), Session->GetCheckpointState(), ECatrunCheckpointState::Failed);
    TestEqual(TEXT("Metadata write does not claim to have saved the failed clock mutation"), ProfileSaved->Stage1RemainingMs, 500000);
    TestEqual(TEXT("Failed clock mutation remains in live state"), Session->GetRemainingSeconds(TEXT("Stage1")), 480.f);
    Session->FlushTrackedProgress();
    Backend.Drain();
    const auto* ClockSaved = Session->LoadSavedProgress();
    TestTrue(TEXT("Later flush still commits the previously failed time alongside cinematic history"),
        ClockSaved && ClockSaved->Stage1RemainingMs == 480000 && ClockSaved->bOpeningSeen);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunCinematicArrivalRetryTest, "Catrun.LevelFlow.CinematicWritePreservesArrivalRetryAndFailureStatus", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunCinematicArrivalRetryTest::RunTest(const FString&)
{
    const auto Init = UWorld::InitializationValues().AllowAudioPlayback(false).CreatePhysicsScene(false).CreateNavigation(false).CreateAISystem(false);
    UWorld* World = UWorld::CreateWorld(EWorldType::Game, false, NAME_None, nullptr, true, ERHIFeatureLevel::Num, &Init);
    auto* Settings = GetMutableDefault<UCatrunLevelFlowSettings>();
    TGuardValue<TArray<FCatrunStageRoute>> RestoreRoutes(Settings->Stages, Settings->Stages);
    Settings->Stages.Reset();
    auto& First = Settings->Stages.AddDefaulted_GetRef(); First.StageId = TEXT("Stage1"); First.Map = TSoftObjectPtr<UWorld>(FSoftObjectPath(TEXT("/Game/Test/Stage1")));
    const FString Package = World->GetOutermost()->GetName();
    auto& Second = Settings->Stages.AddDefaulted_GetRef(); Second.StageId = TEXT("Stage2"); Second.Map = TSoftObjectPtr<UWorld>(FSoftObjectPath(Package));
    AddExpectedError(TEXT("Checkpoint write failed; prior bytes restored."), EAutomationExpectedErrorFlags::Contains, 1);
    for (bool bRetrySucceeds : {true, false})
    {
        FCheckpointBackend Backend;
        auto* Seed = NewObject<UCatrunProgressSave>(); Seed->SchemaVersion = 4; Seed->StageId = TEXT("Stage1");
        UGameplayStatics::SaveGameToMemory(Seed, Backend.Bytes);
        Backend.WriteResults = bRetrySucceeds ? TArray<bool>{false, true, true, true} : TArray<bool>{false, true, true, false, true};
        auto* Session = NewCinematicSession(Backend);
        Session->AcceptTravel(Package, true, true, ECatrunArrivalRestart::Clear);
        Session->Arrive(Package);
        Session->SaveArrivalCheckpoint(*World);
        Session->MarkOpeningSeen();
        Backend.Drain();
        const auto* Saved = Session->LoadSavedProgress();
        if (!TestNotNull(TEXT("Arrival/profile queue leaves a valid slot"), Saved)) { World->DestroyWorld(false); return false; }
        TestTrue(TEXT("Independent metadata succeeds in both cases"), Saved->bOpeningSeen);
        TestEqual(TEXT("Arrival retry still decides the durable stage"), Saved->StageId, FName(bRetrySucceeds ? TEXT("Stage2") : TEXT("Stage1")));
        TestEqual(TEXT("Successful profile cannot conceal failed arrival retry"), Session->GetCheckpointState(),
            bRetrySucceeds ? ECatrunCheckpointState::Saved : ECatrunCheckpointState::Failed);
        TestEqual(TEXT("One arrival retry follows metadata, with bounded rollback"), Backend.Writes, bRetrySucceeds ? 4 : 5);
    }
    World->DestroyWorld(false);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunCinematicFailureTest, "Catrun.LevelFlow.CinematicSaveFailureCanRetryWithoutLosingPriorBytes", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunCinematicFailureTest::RunTest(const FString&)
{
    FCheckpointBackend Backend;
    auto* Seed = NewObject<UCatrunProgressSave>(); Seed->SchemaVersion = 4; Seed->StageId = TEXT("Stage1"); Seed->Stage1RemainingMs = 456000;
    UGameplayStatics::SaveGameToMemory(Seed, Backend.Bytes);
    const TArray<uint8> Original = Backend.Bytes;
    Backend.WriteResults = {false, true, true};
    auto* Session = NewCinematicSession(Backend);
    AddExpectedError(TEXT("Checkpoint write failed; prior bytes restored."), EAutomationExpectedErrorFlags::Contains, 1);
    TestTrue(TEXT("Completed ending is accepted for saving"), Session->MarkEndingSeen(ECatrunEnding::Stay));
    Backend.Drain();
    TestEqual(TEXT("Failed persistence is exposed to Blueprint callers"), Session->GetCheckpointState(), ECatrunCheckpointState::Failed);
    TestTrue(TEXT("Rollback preserves every prior byte"), Backend.Bytes == Original);
    TestTrue(TEXT("A repeated completion retries an unpersisted watch"), Session->MarkEndingSeen(ECatrunEnding::Stay));
    Backend.Drain();
    TestEqual(TEXT("Retry succeeds"), Session->GetCheckpointState(), ECatrunCheckpointState::Saved);
    TestTrue(TEXT("The completed ending survives a new process-style session"), NewCinematicSession(Backend)->CanSkipEnding(ECatrunEnding::Stay));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunCinematicInvalidSaveTest, "Catrun.LevelFlow.CinematicWritesProtectInvalidAndFutureSlots", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunCinematicInvalidSaveTest::RunTest(const FString&)
{
    TArray<TArray<uint8>> InvalidSlots = {TArray<uint8>(), TArray<uint8>{1,2,3,4}};
    for (int32 Case = 0; Case < 6; ++Case)
    {
        auto* Invalid = NewObject<UCatrunProgressSave>(); Invalid->SchemaVersion = 5; Invalid->bOpeningSeen = true;
        switch (Case)
        {
        case 0: Invalid->SchemaVersion = 99; Invalid->StageId = TEXT("Stage1"); break;
        case 1: Invalid->SchemaVersion = 4; Invalid->StageId = TEXT("Stage1"); break; // new field under old schema
        case 2: Invalid->StageId = TEXT("Stage1"); Invalid->EndingsSeen = 4; break;
        case 3: Invalid->HighestUnlockedStageId = TEXT("Stage2"); break; // profile cannot unlock chapters
        case 4: Invalid->Stage1RemainingMs = 1000; break; // profile cannot invent a clock
        case 5: Invalid->SchemaVersion = 4; Invalid->bOpeningSeen = false; break; // legacy None is not a profile
        }
        TArray<uint8> Bytes; UGameplayStatics::SaveGameToMemory(Invalid, Bytes); InvalidSlots.Add(MoveTemp(Bytes));
    }
    AddExpectedError(TEXT("Existing checkpoint"), EAutomationExpectedErrorFlags::Contains, InvalidSlots.Num());
    for (const auto& Original : InvalidSlots)
    {
        FCheckpointBackend Backend; Backend.bExists = false;
        auto* Session = NewCinematicSession(Backend);
        TestFalse(TEXT("Missing-slot observation resolves without enabling skip"), Session->CanSkipOpening());
        // A corrupt/unsupported slot appears after the initial read; writer must recheck it.
        Backend.bExists = true; Backend.Bytes = Original;
        TestTrue(TEXT("Request is accepted before asynchronous baseline validation"), Session->MarkOpeningSeen());
        Backend.Drain();
        TestEqual(TEXT("Invalid baseline is reported as failed"), Session->GetCheckpointState(), ECatrunCheckpointState::Failed);
        TestTrue(TEXT("No bytes are replaced and no write is attempted"), Backend.Writes == 0 && Backend.Bytes == Original);
        auto* Fresh = NewCinematicSession(Backend);
        TestFalse(TEXT("Fresh session cannot turn invalid bytes into a skip entitlement"), Fresh->CanSkipOpening());
        TestFalse(TEXT("Unresolved invalid progress blocks marking"), Fresh->MarkEndingSeen(ECatrunEnding::Stay));
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunCinematicShutdownTest, "Catrun.LevelFlow.CinematicOnlySaveDrainsOnShutdown", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunCinematicShutdownTest::RunTest(const FString&)
{
    FCheckpointBackend Backend; Backend.bExists = false;
    auto* Session = NewCinematicSession(Backend);
    Session->MarkOpeningSeen();
    TestTrue(TEXT("Cinematic write is pending before shutdown"), Session->IsSavePending());
    Session->Deinitialize();
    TestTrue(TEXT("Shutdown drains the profile write without requiring a tracked world"), NewCinematicSession(Backend)->CanSkipOpening());
    return true;
}
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunEndingTestNonPersistentTest,"Catrun.LevelFlow.EndingTestSessionNeverWritesProgress",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FCatrunEndingTestNonPersistentTest::RunTest(const FString&)
{
    FCheckpointBackend Backend;Backend.bExists=false;
    auto* Session=NewCinematicSession(Backend);
    TestFalse(TEXT("Unrelated sessions cannot opt in through the public API"),Session->EnableNonPersistentEndingTestSession());
    Session->Arrive(TEXT("/Game/Maps/Tests/Stage3_EndingTest_20261204_Copy"));
    TestFalse(TEXT("Similar map names are not test sessions"),Session->IsNonPersistentEndingTestSession());
    Session->Arrive(TEXT("/Game/Maps/Tests/Stage3_EndingTest_20261204"));
    TestTrue(TEXT("Exact test arrival latches before actor BeginPlay"),Session->IsNonPersistentEndingTestSession());
    TestTrue(TEXT("Real epilogue completion still accepted"),Session->MarkEndingSeen(ECatrunEnding::Leave));
    TestTrue(TEXT("Replay history works within the transient session"),Session->CanSkipEnding(ECatrunEnding::Leave));
    BeginCinematicTestStage(*Session,TEXT("Stage1"));
    Session->MarkOnboardingCompleted(CinematicStagePackage(TEXT("Stage1")));
    Session->SaveCurrentCheckpoint(CinematicStagePackage(TEXT("Stage1")));
    Session->MarkOpeningSeen();Session->FlushTrackedProgress();Backend.Drain();
    TestTrue(TEXT("Test protection survives travel to ordinary maps/menu"),Session->IsNonPersistentEndingTestSession());
    TestEqual(TEXT("Cinematic, onboarding and checkpoint operations never write"),Backend.Writes,0);
    TestFalse(TEXT("No real save is pending"),Session->IsSavePending());
    Session->Deinitialize();
    TestEqual(TEXT("Shutdown also leaves the profile untouched"),Backend.Writes,0);
    TestFalse(TEXT("A fresh production session never inherits the test latch"),NewCinematicSession(Backend)->IsNonPersistentEndingTestSession());
    return true;
}
#endif
