#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "Interaction/BasketExitMath.h"
#include "Interaction/CatrunHideBasket.h"
#include "Components/SceneComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "Engine/Engine.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/BoxComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "PhysicsEngine/BodySetup.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/PlayerInput.h"
#include "InputKeyEventArgs.h"
#include "Interaction/CatrunBasketInteractionComponent.h"
#include "Perception/CatrunSafeRestore.h"
#include "Perception/CatrunGroundSupport.h"
#include "Settings/CatrunInputBindings.h"
#include "Settings/CatrunUserSettings.h"
#include "Interaction/CatrunPuzzleSuspension.h"

namespace
{
	struct FBasketCollisionFixture
	{
		UWorld* World;
		ACharacter* Cat;
		APlayerController* PC;
		ACatrunHideBasket* Basket;
		UCatrunBasketInteractionComponent* Actions;
		AActor* Floor;
		FBasketCollisionFixture()
		{
			const auto Init = UWorld::InitializationValues().AllowAudioPlayback(false)
				.CreatePhysicsScene(true).CreateNavigation(false).CreateAISystem(false);
			World = UWorld::CreateWorld(EWorldType::Game, false, NAME_None, nullptr, true, ERHIFeatureLevel::Num, &Init);
			GEngine->CreateNewWorldContext(EWorldType::Game).SetCurrentWorld(World);
			World->InitializeActorsForPlay(FURL());
			Floor = Box(FVector(0,0,-10), FVector(500,500,10));
			FActorSpawnParameters Spawn;
			Spawn.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
			Cat = World->SpawnActor<ACharacter>(FVector(200,0,100), FRotator::ZeroRotator, Spawn);
			Cat->GetCapsuleComponent()->SetCapsuleSize(20.f,24.f);
			Cat->SetActorLocation(FVector(200,0,26));
			PC = World->SpawnActor<APlayerController>();
			PC->Possess(Cat);
			// Possession restarts a Character and resets its default movement mode.
			Cat->GetCharacterMovement()->SetMovementMode(MOVE_Flying);
			PC->PlayerInput = NewObject<UPlayerInput>(PC);
			if (!PC->PlayerCameraManager) PC->PlayerCameraManager = World->SpawnActor<APlayerCameraManager>();
			FMinimalViewInfo View;
			View.Rotation = FRotator(-55,-135,0);
			PC->PlayerCameraManager->SetCameraCachePOV(View);
			Basket = World->SpawnActor<ACatrunHideBasket>();
			auto* Root = NewObject<USceneComponent>(Basket);
			Basket->SetRootComponent(Root);
			Root->RegisterComponent();
			Basket->SetActorLocation(FVector(0,0,26));
			Basket->OpenDirectionLocal = FVector(-1,1,0);
			Actions = NewObject<UCatrunBasketInteractionComponent>(Cat);
			Actions->RegisterComponent();
			Actions->CatOwner = Cat;
			Actions->EnterAnimation = nullptr;
			Actions->ExitAnimation = nullptr;
			Actions->BeginPlay();
		}
		~FBasketCollisionFixture()
		{
			GEngine->DestroyWorldContext(World);
			World->DestroyWorld(false);
		}
		AActor* Box(const FVector& Location, const FVector& Extent)
		{
			auto* Actor = World->SpawnActor<AActor>();
			auto* Shape = NewObject<UBoxComponent>(Actor);
			Actor->SetRootComponent(Shape);
			Shape->SetBoxExtent(Extent);
			Shape->SetCollisionProfileName(TEXT("BlockAllDynamic"));
			Shape->RegisterComponent();
			Actor->SetActorLocation(Location);
			return Actor;
		}
		AActor* MeshFloor(UStaticMesh* Mesh, const FVector& Location)
		{
			Mesh->GetBodySetup()->CreatePhysicsMeshes();
			auto* Actor = World->SpawnActor<AActor>();
			auto* Shape = NewObject<UStaticMeshComponent>(Actor);
			Actor->SetRootComponent(Shape);
			Shape->SetStaticMesh(Mesh);
			Shape->SetCollisionProfileName(TEXT("BlockAll"));
			Actor->SetActorLocation(Location);
			Shape->RegisterComponent();
			return Actor;
		}
		bool SweepCapsule(FHitResult& Hit, const FVector& From, const FVector& To, const FCollisionQueryParams& Params) const
		{
			const auto* Capsule = Cat->GetCapsuleComponent();
			return World->SweepSingleByChannel(Hit, From, To, Capsule->GetComponentQuat(), Capsule->GetCollisionObjectType(),
				Capsule->GetCollisionShape(), Params, FCollisionResponseParams(Capsule->GetCollisionResponseToChannels()));
		}
		void Keys(std::initializer_list<FKey> Pressed)
		{
			PC->PlayerInput->FlushPressedKeys();
			for (const FKey Key : Pressed)
				PC->PlayerInput->InputKey(FInputKeyEventArgs(nullptr, INPUTDEVICEID_NONE, Key, IE_Pressed, 1.f, false, 0));
			PC->PlayerInput->ProcessInputStack(TArray<UInputComponent*>(), .016f, false);
		}
	};
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunCapsuleGroundSupportTest, "Catrun.Basket.CommonCapsuleSupportSafety",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunCapsuleGroundSupportTest::RunTest(const FString&)
{
	FBasketCollisionFixture F;
	auto* Capsule = F.Cat->GetCapsuleComponent();
	FCollisionQueryParams Params(SCENE_QUERY_STAT(CapsuleSupportRegression), false, F.Cat);
	FHitResult Hit;
	FVector Center;
	const FVector Reference(0,0,26);
	TestTrue(TEXT("Actual capsule finds supported center at unchanged XY"),
		CatrunGround::FindSupport(*Capsule, Reference, 50, 100, Params, Hit, Center) && Center.Equals(Reference,.01));
	TestFalse(TEXT("Support outside the bounded center sweep is rejected"),
		CatrunGround::FindSupport(*Capsule, Reference, 0, 1, Params, Hit, Center));
	auto* FloorShape = Cast<UBoxComponent>(F.Floor->GetRootComponent());
	FloorShape->SetCollisionObjectType(ECC_WorldStatic);
	FloorShape->SetCollisionResponseToChannel(ECC_Pawn,ECR_Ignore);
	FloorShape->SetCollisionResponseToChannel(ECC_PhysicsBody,ECR_Block);
	Capsule->SetCollisionObjectType(ECC_PhysicsBody);
	TestTrue(TEXT("Support uses actual capsule object channel rather than a Pawn profile"),
		CatrunGround::FindSupport(*Capsule, Reference, 50, 100, Params, Hit, Center));
	Capsule->SetCollisionResponseToChannel(ECC_WorldStatic,ECR_Ignore);
	TestFalse(TEXT("Actual custom capsule response can exclude otherwise blocking floor"),
		CatrunGround::FindSupport(*Capsule, Reference, 50, 100, Params, Hit, Center));
	Capsule->SetCollisionObjectType(ECC_Pawn);
	Capsule->SetCollisionResponseToChannel(ECC_WorldStatic,ECR_Block);
	Capsule->SetCollisionResponseToChannel(ECC_Pawn,ECR_Block);
	FloorShape->SetCollisionResponseToChannel(ECC_Pawn,ECR_Block);
	FActorSpawnParameters Spawn; Spawn.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	auto* PawnFloor = F.World->SpawnActor<ACharacter>(FVector(0,0,50),FRotator::ZeroRotator,Spawn);
	PawnFloor->GetCapsuleComponent()->SetCapsuleSize(30,30);
	PawnFloor->GetCapsuleComponent()->SetCollisionResponseToAllChannels(ECR_Block);
	TestFalse(TEXT("A Pawn cannot become walkable support or be searched through for floor below"),
		CatrunGround::FindSupport(*Capsule,FVector(0,0,120),50,150,Params,Hit,Center));
	TestTrue(TEXT("No-Pawn rejection exercised an actual Pawn support hit"),Hit.GetActor()==PawnFloor);
	PawnFloor->Destroy();
	auto* Penetrating = F.Box(FVector(0,0,76),FVector(30,30,30));
	TestFalse(TEXT("Initial sweep penetration cannot enable support"),
		CatrunGround::FindSupport(*Capsule,Reference,50,100,Params,Hit,Center));
	TestTrue(TEXT("Penetration fixture actually starts inside geometry"),Hit.bStartPenetrating);
	Penetrating->Destroy();
	F.Floor->Destroy();
	auto* Steep = F.Box(FVector::ZeroVector,FVector(500,500,5));
	Steep->SetActorRotation(FRotator(60,0,0));
	TestFalse(TEXT("Wholly steep support cannot enable a landing"),
		CatrunGround::FindSupport(*Capsule,Reference,50,100,Params,Hit,Center));
	TestTrue(TEXT("Steep rejection exercises a real nonpenetrating sloped hit"),
		Hit.IsValidBlockingHit() && Hit.ImpactNormal.Z<.65f);
	Steep->Destroy();
	auto* Movement = F.Cat->GetCharacterMovement();
	Movement->SetWalkableFloorZ(.71f);
	auto* MarginalSlope = F.Box(FVector::ZeroVector,FVector(500,500,5));
	MarginalSlope->SetActorRotation(FRotator(47,0,0));
	const bool bAcceptsMarginalSlope = CatrunGround::FindSupport(*Capsule,Reference,50,100,Params,Hit,Center);
	TestTrue(TEXT("Actual nonpenetrating face meets the shared .65 threshold but not the movement limit"),
		Hit.IsValidBlockingHit() && Hit.GetActor()==MarginalSlope && Hit.ImpactNormal.Z>=.65f && Hit.ImpactNormal.Z<.71f
		&& !Movement->IsWalkable(Hit));
	TestFalse(TEXT("A slope the owner cannot walk on cannot support a landing"), bAcceptsMarginalSlope);
	Movement->SetWalkableFloorZ(.65f);
	TestTrue(TEXT("The same face supports a character whose movement can walk on it"),
		CatrunGround::FindSupport(*Capsule,Reference,50,100,Params,Hit,Center) && Movement->IsWalkable(Hit));
	MarginalSlope->Destroy();
	TestFalse(TEXT("Absent floor is rejected"),CatrunGround::FindSupport(*Capsule,Reference,50,100,Params,Hit,Center));
	F.Box(FVector(-100,0,-10),FVector(50,100,10));
	F.Box(FVector(100,0,-10),FVector(50,100,10));
	TestFalse(TEXT("A real opening wider than the capsule footprint is not bridged"),
		CatrunGround::FindSupport(*Capsule,Reference,50,100,Params,Hit,Center));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunBasketComplexSupportTest, "Catrun.Basket.ComplexFloorEntryExitAndOrigin",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunBasketComplexSupportTest::RunTest(const FString&)
{
	FBasketCollisionFixture F;
	auto* Mesh = LoadObject<UStaticMesh>(nullptr,TEXT("/Game/Environment/Stage1/Meshes/Floors/SM_Stage01_Floor_Storage.SM_Stage01_Floor_Storage"));
	if (!TestNotNull(TEXT("Existing complex storage-floor mesh loads without editing any saved map"),Mesh)
		|| !TestNotNull(TEXT("Storage floor has its actual collision body"),Mesh->GetBodySetup())) return false;
	F.Floor->Destroy();
	F.Floor = F.MeshFloor(Mesh,FVector(800,1750,-20));
	const FVector Origin(772.5,1770,25.35), Reference(772.5,1852,25.35);
	F.Basket->SetActorLocation(Origin);
	F.Basket->OpenDirectionLocal = FVector(-1,1,0);
	F.Cat->SetActorLocation(FVector(772.5,1872,25.35));
	FCollisionQueryParams Params(SCENE_QUERY_STAT(StorageSeamRegression),false,F.Cat);
	FHitResult Ray, Support;
	FVector Landing;
	TestTrue(TEXT("Old center ray really hits the storage stone seam"),F.World->LineTraceSingleByChannel(
		Ray,Reference+FVector(0,0,50),Reference-FVector(0,0,100),ECC_Visibility,Params));
	TestTrue(TEXT("Center ray's steep detail normal reproduces the old rejection"),Ray.ImpactNormal.Z<.65f);
	TestTrue(TEXT("Full actual capsule finds a walkable stone face at the same XY"),
		CatrunGround::FindSupport(*F.Cat->GetCapsuleComponent(),Reference,50,100,Params,Support,Landing));
	TestTrue(TEXT("Grounding preserves exact target XY and uses center-at-contact plus 2cm"),
		FMath::IsNearlyEqual(Landing.X,Reference.X,.001) && FMath::IsNearlyEqual(Landing.Y,Reference.Y,.001)
		&& FMath::IsNearlyEqual(Landing.Z,Support.Location.Z+2,.001));
	TestTrue(TEXT("Support matches the calibrated saved mesh landing"),FMath::IsNearlyEqual(Landing.Z,24.771014,.05));
	FVector Entry;
	TestTrue(TEXT("Common entry query accepts the supported rough-floor point"),F.Actions->TestEntry(F.Basket,Entry));
	FVector CurrentSupport;
	TestTrue(TEXT("Current position has actual capsule support"),CatrunGround::FindSupport(*F.Cat->GetCapsuleComponent(),
		F.Cat->GetActorLocation(),2,F.Cat->GetCharacterMovement()->MaxStepHeight+2,Params,Support,CurrentSupport));
	TestTrue(TEXT("Entry starts at the cat's current supported position without radial staging"),Entry.Equals(CurrentSupport,.01));
	F.Basket->TryOccupy(F.Cat);
	F.Actions->EnterBasket(F.Basket,Entry);
	F.Actions->FinishEnter();
	FMinimalViewInfo GroundView; GroundView.Rotation=FRotator(-55,0,0); F.PC->PlayerCameraManager->SetCameraCachePOV(GroundView);
	F.Keys({UCatrunInputBindings::GetEffectiveKey(ECatrunInputSlot::Right)});
	F.Actions->UpdateExitCandidate(true);
	TestTrue(TEXT("Single right key selects world +Y on the complex floor"),F.Actions->ExitWorldDirection.Equals(FVector(0,1,0),.001));
	TestTrue(TEXT("Actual complex-floor single-key exit is available"),F.Actions->CanExit);
	TestTrue(TEXT("Component commits the same shape-supported exact XY/Z"),F.Actions->ExitWorldLocation.Equals(Landing,.01));
	TestTrue(TEXT("Preview landing stays centered despite an off-center support contact"),
		FMath::IsNearlyEqual(F.Actions->FloorLocation.X,Reference.X,.001) && FMath::IsNearlyEqual(F.Actions->FloorLocation.Y,Reference.Y,.001));
	FVector OriginalSupport;
	TestTrue(TEXT("Hidden origin is independently supported by the same actual mesh"),
		CatrunGround::FindSupport(*F.Cat->GetCapsuleComponent(),Origin,50,100,Params,Support,OriginalSupport));
	// Move only this transient basket so its hidden origin is now the proven center-ray seam.
	F.Basket->SetActorLocation(Reference);
	TestTrue(TEXT("Production grounded-origin query also accepts capsule support on the seam"),F.Actions->IsBasketExitPathClear(OriginalSupport));
	F.Basket->SetActorLocation(Origin);
	F.Actions->ExitBasket();
	TestEqual(TEXT("Normal confirmation accepts the exact rough-floor landing"),F.Actions->BasketPhase,ECatrunBasketPhase::Exiting);
	F.Actions->FinishExit();
	TestEqual(TEXT("Clear rough-floor exit completes with collision restored"),F.Actions->BasketPhase,ECatrunBasketPhase::Outside);
	TestTrue(TEXT("Successful rough-floor exit retains exact accepted placement"),F.Cat->GetActorLocation().Equals(Landing,.01) && F.Cat->GetActorEnableCollision());
	{
		FBasketCollisionFixture Bounds;
		Bounds.Basket->OpenDirectionLocal=FVector(1,0,0);
		FVector BoundedEntry;
		Bounds.Floor->SetActorLocation(FVector(0,0,-64)); // floor exceeds the normal movement step distance
		TestFalse(TEXT("Entry still requires supporting floor within normal movement reach"),
			Bounds.Actions->TestEntry(Bounds.Basket,BoundedEntry));
		Bounds.Floor->SetActorLocation(FVector(0,0,-33)); // surface -23, capsule center 3
		TestTrue(TEXT("Entry accepts a supported floor within a normal step"),
			Bounds.Actions->TestEntry(Bounds.Basket,BoundedEntry));
		TestTrue(TEXT("Entry keeps current XY while grounding the capsule"),BoundedEntry.Equals(FVector(200,0,3),.01));
		Bounds.Floor->SetActorLocation(FVector(0,0,-100)); // surface -90, below exit/origin's -74 lower bound
		Bounds.Basket->TryOccupy(Bounds.Cat);
		Bounds.Actions->EnterBasket(Bounds.Basket,FVector(82,0,26));
		Bounds.Keys({});
		Bounds.Actions->FinishEnter();
		TestFalse(TEXT("Exit candidate cannot extend the former floor range through its capsule height"),Bounds.Actions->CanExit);
		TestFalse(TEXT("Grounded origin retains the same former surface range"),
			Bounds.Actions->IsBasketExitPathClear(FVector(-82,0,-64)));
		Bounds.Floor->SetActorLocation(FVector(0,0,-83)); // surface -73, just inside the old range
		Bounds.Actions->ExitWorldDirection=FVector(1,0,0); // Explicit direction; no automatic exit selection.
		Bounds.Actions->UpdateExitCandidate(true);
		TestTrue(TEXT("Exit and origin still accept a supported floor inside the old lower bound"),Bounds.Actions->CanExit);
		Bounds.Actions->AbortBasket();
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunRoughRestoreSupportTest, "Catrun.Basket.CommonRestoreFallbackOnComplexFloor",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunRoughRestoreSupportTest::RunTest(const FString&)
{
	FBasketCollisionFixture F;
	auto* Mesh = LoadObject<UStaticMesh>(nullptr,TEXT("/Game/Environment/Stage1/Meshes/Floors/SM_Stage01_Floor_Storage.SM_Stage01_Floor_Storage"));
	if (!TestNotNull(TEXT("Actual storage floor loads for shared restoration regression"),Mesh)
		|| !TestNotNull(TEXT("Actual floor collision body exists"),Mesh->GetBodySetup())) return false;
	F.Floor->Destroy();
	F.Floor = F.MeshFloor(Mesh,FVector(800,1750,-20));
	F.Cat->GetCapsuleComponent()->SetCollisionResponseToChannel(ECC_Pawn,ECR_Block);
	const FVector FirstFallback(772.5,1852,24.771014);
	const FTransform Desired(FRotator::ZeroRotator,FirstFallback-FVector(44,0,0));
	F.Cat->SetActorTransform(Desired);
	FActorSpawnParameters Spawn; Spawn.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	auto* Occupant = F.World->SpawnActor<ACharacter>(Desired.GetLocation(),FRotator::ZeroRotator,Spawn);
	Occupant->GetCapsuleComponent()->SetCapsuleSize(20,24);
	Occupant->GetCapsuleComponent()->SetCollisionResponseToChannel(ECC_Pawn,ECR_Block);
	TestFalse(TEXT("The desired return footprint is actually occupied by a Pawn"),CatrunRestore::IsPlacementClear(*F.Cat,Desired));
	TestTrue(TEXT("First fallback endpoint is collision-clear on the actual stone floor"),
		CatrunRestore::IsPlacementClear(*F.Cat,FTransform(FRotator::ZeroRotator,FirstFallback)));
	TestTrue(TEXT("Shared restoration finds the reachable rough-floor fallback"),CatrunRestore::PlaceForCollision(*F.Cat,Desired,true));
	TestTrue(TEXT("Fallback retains bounded-ring ordering and accepts supported seam XY"),F.Cat->GetActorLocation().Equals(FirstFallback,.05));
	TestTrue(TEXT("Restoration's final accepted capsule remains collision-clear"),CatrunRestore::IsPlacementClear(*F.Cat,F.Cat->GetActorTransform()));
	Occupant->Destroy();
	const FTransform Airborne(FRotator::ZeroRotator,FVector(1100,1900,500));
	TestTrue(TEXT("Initial desired airborne placement semantics remain intact without requiring floor"),CatrunRestore::PlaceForCollision(*F.Cat,Airborne,true));
	TestTrue(TEXT("Clear initial desired placement is committed exactly"),F.Cat->GetActorTransform().Equals(Airborne,.001));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunBasketEntryTransitProfileTest, "Catrun.Basket.EntryRespectsPhysicalCapsuleProfile",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunBasketEntryTransitProfileTest::RunTest(const FString&)
{
	FBasketCollisionFixture F;
	F.Basket->OpenDirectionLocal=FVector(1,0,0);
	const FVector Start(200,0,26), Approach(82,0,26);
	FVector Entry;
	if (!TestTrue(TEXT("Clear entry starts where the cat is standing"), F.Actions->TestEntry(F.Basket,Entry) && Entry.Equals(Start,.01)))
		return false;
	auto* Wall = F.Box(FVector(140,0,26),FVector(2,30,26));
	auto* WallShape = CastChecked<UBoxComponent>(Wall->GetRootComponent());
	WallShape->SetCollisionResponseToChannel(ECC_Pawn,ECR_Block);
	TestFalse(TEXT("A wall blocking Pawn and Visibility prevents entry"), F.Actions->TestEntry(F.Basket,Entry));
	WallShape->SetCollisionResponseToChannel(ECC_Visibility,ECR_Ignore);
	FHitResult Hit;
	const FCollisionQueryParams Params(SCENE_QUERY_STAT(BasketEntryPhysicalFixture),false,F.Cat);
	if (!TestTrue(TEXT("Actual capsule sweep hits the wall that ignores Visibility"),
		F.SweepCapsule(Hit,Start,Approach,Params) && Hit.IsValidBlockingHit() && Hit.GetActor()==Wall)) return false;
	TestFalse(TEXT("Entry rejects a physically blocked approach even when the wall ignores Visibility"),
		F.Actions->TestEntry(F.Basket,Entry));
	Wall->SetActorLocation(FVector(41,0,26));
	WallShape->SetCollisionResponseToChannel(ECC_Pawn,ECR_Ignore);
	WallShape->SetCollisionResponseToChannel(ECC_Visibility,ECR_Block);
	TestFalse(TEXT("The independent visual guard still rejects a blocked view into the basket"),
		F.Actions->TestEntry(F.Basket,Entry));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunBasketProximityTest, "Catrun.Basket.ProximityPromptMatchesReachableEntry",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunBasketProximityTest::RunTest(const FString&)
{
	FBasketCollisionFixture F;
	F.Cat->GetCharacterMovement()->SetMovementMode(MOVE_Walking);
	F.Cat->SetActorLocation(FVector(100,0,26));
	TestTrue(TEXT("A basket without optional HiddenPoint uses its actor location"),F.Actions->CanEnterNearbyBasket());
	F.Basket->SetActorLocation(FVector::ZeroVector);
	TestTrue(TEXT("A floor-level basket pivot does not fail a trace into the floor"),F.Actions->CanEnterNearbyBasket());
	F.Basket->SetActorLocation(FVector(0,0,26));
	auto* Anchor = NewObject<USceneComponent>(F.Basket,TEXT("HiddenPoint"));
	Anchor->SetupAttachment(F.Basket->GetRootComponent());
	Anchor->RegisterComponent();
	F.Basket->PostInitializeComponents();
	F.Basket->OpenDirectionLocal=FVector(1,0,0);
	F.Cat->GetCharacterMovement()->SetMovementMode(MOVE_Walking);
	for (int32 Sector=0; Sector<8; ++Sector)
	{
		const FVector Direction=FRotator(0,Sector*45.f,0).Vector();
		const bool bExpected=true;
		for (const float Distance : {40.f, 100.f})
		{
			F.Cat->SetActorLocation(F.Basket->GetHiddenLocation()+Direction*Distance);
			for (const float Yaw : {0.f,180.f})
			{
				F.Cat->SetActorRotation(FRotator(0,Yaw,0));
				TestEqual(TEXT("All eight approach sides work regardless of cat facing"),F.Actions->CanEnterNearbyBasket(),bExpected);
			}
		}
	}
	F.Cat->SetActorLocation(FVector(100,0,26));
	Anchor->SetRelativeLocation(FVector(0,0,74));
	TestTrue(TEXT("Anchor height does not shrink horizontal interaction reach"),F.Actions->CanEnterNearbyBasket());
	Anchor->SetRelativeLocation(FVector(0,0,200));
	TestFalse(TEXT("A basket on another storey is not reachable"),F.Actions->CanEnterNearbyBasket());
	Anchor->SetRelativeLocation(FVector::ZeroVector);
	F.Cat->SetActorLocation(F.Basket->GetHiddenLocation());
	TestTrue(TEXT("Standing at the basket center does not require a nonzero approach angle"),F.Actions->CanEnterNearbyBasket());
	F.Cat->SetActorLocation(FVector(100,0,26));
	F.Actions->Busy=true;
	TestFalse(TEXT("Busy suppresses prompt eligibility"),F.Actions->CanEnterNearbyBasket()); F.Actions->Busy=false;
	F.Actions->IsHidden=true;
	TestFalse(TEXT("Hidden suppresses prompt eligibility"),F.Actions->CanEnterNearbyBasket()); F.Actions->IsHidden=false;
	F.PC->SetIgnoreMoveInput(true);
	TestFalse(TEXT("Cinematic input lock suppresses prompt eligibility"),F.Actions->CanEnterNearbyBasket()); F.PC->SetIgnoreMoveInput(false);
	auto* Guard=F.World->GetSubsystem<UCatrunPuzzleSuspension>(); Guard->Acquire(F.Basket);
	TestFalse(TEXT("Reveal suspension suppresses prompt eligibility"),F.Actions->CanEnterNearbyBasket()); Guard->Release(F.Basket);
	F.Basket->TryOccupy(F.Cat);
	TestFalse(TEXT("Occupied basket cannot advertise interaction"),F.Actions->CanEnterNearbyBasket()); F.Basket->Release(F.Cat);
	F.Cat->SetActorLocation(FVector(120,0,26));
	TestFalse(TEXT("Leaving range removes eligibility"),F.Actions->CanEnterNearbyBasket());
	F.Cat->SetActorLocation(FVector(100,0,26));
	auto* Rear = F.Box(FVector(82,0,26),FVector(2,30,26));
	F.Basket->ExternalBody=Rear;
	TestTrue(TEXT("Nearby F can cross its own shell without moving to a fixed staging point"),F.Actions->CanEnterNearbyBasket());
	Rear->SetActorLocation(FVector(50,0,26));
	TestTrue(TEXT("The deliberate entry may cross its own shell"),F.Actions->CanEnterNearbyBasket());
	auto* Wall=F.Box(FVector(25,0,26),FVector(2,30,26));
	CastChecked<UBoxComponent>(Wall->GetRootComponent())->SetCollisionResponseToChannel(ECC_Visibility,ECR_Ignore);
	TestFalse(TEXT("Basket body cannot mask a separate physical blocker toward the hidden point"),F.Actions->CanEnterNearbyBasket());
	Wall->Destroy(); Rear->Destroy();
	FActorSpawnParameters Spawn;
	Spawn.SpawnCollisionHandlingOverride=ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	auto* Other=F.World->SpawnActor<ACatrunHideBasket>(FVector::ZeroVector,FRotator::ZeroRotator,Spawn);
	auto* OtherRoot=NewObject<USceneComponent>(Other,TEXT("ReachableBasketRoot"));
	Other->SetRootComponent(OtherRoot); OtherRoot->RegisterComponent();
	Other->SetActorLocation(FVector(100,105,26));
	Wall=F.Box(FVector(50,0,26),FVector(2,10,26));
	TestTrue(TEXT("A blocked nearest basket does not hide a slightly farther reachable basket"),F.Actions->CanEnterNearbyBasket());
	Other->TryOccupy(F.Cat);
	TestFalse(TEXT("The alternative must also be unoccupied"),F.Actions->CanEnterNearbyBasket());
	Other->Destroy(); Wall->Destroy();
	F.Cat->SetActorLocation(FVector(40,0,26));
	F.Actions->TryInteract();
	TestEqual(TEXT("F commits the same close eligible basket advertised by the prompt"),F.Actions->BasketPhase,ECatrunBasketPhase::Entering);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunBasketExitTransitProfileTest, "Catrun.Basket.ExitRespectsCustomCapsuleChannel",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunBasketExitTransitProfileTest::RunTest(const FString&)
{
	FBasketCollisionFixture F;
	constexpr ECollisionChannel CustomChannel = ECC_GameTraceChannel1;
	auto* Capsule = F.Cat->GetCapsuleComponent();
	Capsule->SetCollisionObjectType(CustomChannel);
	Capsule->SetCollisionResponseToChannel(ECC_WorldDynamic,ECR_Block);
	CastChecked<UBoxComponent>(F.Floor->GetRootComponent())->SetCollisionResponseToChannel(CustomChannel,ECR_Block);
	F.Basket->OpenDirectionLocal = FVector(-1,0,0);
	F.Keys({});
	F.Basket->TryOccupy(F.Cat);
	F.Actions->EnterBasket(F.Basket,FVector(82,0,26));
	F.Actions->FinishEnter();
	F.Actions->ExitWorldDirection=FVector(-1,0,0); F.Actions->UpdateExitCandidate(true,false);
	const FVector Origin(0,0,26), Landing(-82,0,26);
	if (!TestTrue(TEXT("Clear custom-channel exit selects the exact supported landing"),
		F.Actions->CanExit && F.Actions->ExitWorldLocation.Equals(Landing,.01))) return false;
	auto* Wall = F.Box(FVector(-41,0,26),FVector(2,30,26));
	auto* WallShape = CastChecked<UBoxComponent>(Wall->GetRootComponent());
	WallShape->SetCollisionResponseToChannel(ECC_Pawn,ECR_Ignore);
	WallShape->SetCollisionResponseToChannel(CustomChannel,ECR_Block);
	TestTrue(TEXT("Both ends of the custom-channel exit remain clear"),
		CatrunRestore::IsPlacementClear(*F.Cat,FTransform(Origin)) && CatrunRestore::IsPlacementClear(*F.Cat,FTransform(Landing)));
	FHitResult Hit;
	const FCollisionQueryParams Params(SCENE_QUERY_STAT(BasketExitPhysicalFixture),false,F.Cat);
	if (!TestTrue(TEXT("The actual custom capsule sweeps into the wall that ignores Pawn"),
		F.SweepCapsule(Hit,Origin,Landing,Params) && Hit.IsValidBlockingHit() && Hit.GetActor()==Wall)) return false;
	F.Actions->UpdateExitCandidate(true);
	TestFalse(TEXT("A custom capsule transit wall rejects the supported exit candidate"),F.Actions->CanExit);
	F.Actions->ExitBasket();
	TestEqual(TEXT("Confirming a physically blocked exit keeps the cat hidden"),F.Actions->BasketPhase,ECatrunBasketPhase::Hidden);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunRestoreTransitProfileTest, "Catrun.Basket.RestoreRespectsCustomCapsuleChannel",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunRestoreTransitProfileTest::RunTest(const FString&)
{
	FBasketCollisionFixture F;
	constexpr ECollisionChannel CustomChannel = ECC_GameTraceChannel1;
	const FVector Origin(0,0,26), FirstFallback(44,0,26);
	const FTransform Desired(Origin);
	auto* Capsule = F.Cat->GetCapsuleComponent();
	Capsule->SetCollisionObjectType(CustomChannel);
	Capsule->SetCollisionResponseToChannel(ECC_Pawn,ECR_Block);
	Capsule->SetCollisionResponseToChannel(ECC_WorldDynamic,ECR_Block);
	CastChecked<UBoxComponent>(F.Floor->GetRootComponent())->SetCollisionResponseToChannel(CustomChannel,ECR_Block);
	F.Cat->SetActorTransform(Desired);
	FActorSpawnParameters Spawn; Spawn.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	auto* Occupant = F.World->SpawnActor<ACharacter>(Origin,FRotator::ZeroRotator,Spawn);
	Occupant->GetCapsuleComponent()->SetCapsuleSize(20,24);
	Occupant->GetCapsuleComponent()->SetCollisionResponseToChannel(CustomChannel,ECR_Block);
	if (!TestFalse(TEXT("A real Pawn occupies the requested restore position"),CatrunRestore::IsPlacementClear(*F.Cat,Desired)))
		return false;
	if (!TestTrue(TEXT("Without a wall the first ring placement is the +X fallback"),
		CatrunRestore::PlaceForCollision(*F.Cat,Desired,true) && F.Cat->GetActorLocation().Equals(FirstFallback,.01))) return false;
	auto* Wall = F.Box(FVector(22,0,26),FVector(.5,12,24));
	auto* WallShape = CastChecked<UBoxComponent>(Wall->GetRootComponent());
	WallShape->SetCollisionResponseToChannel(ECC_Pawn,ECR_Ignore);
	WallShape->SetCollisionResponseToChannel(CustomChannel,ECR_Block);
	FHitResult Hit;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(RestorePhysicalFixture),false,F.Cat);
	Params.AddIgnoredActor(Occupant);
	TestTrue(TEXT("The wall leaves the first fallback endpoint clear"),
		CatrunRestore::IsPlacementClear(*F.Cat,FTransform(FirstFallback)));
	if (!TestTrue(TEXT("Actual custom capsule hits the wall only after leaving the occupied origin"),
		F.SweepCapsule(Hit,Origin,FirstFallback,Params) && Hit.IsValidBlockingHit() && Hit.GetActor()==Wall)) return false;
	if (!TestTrue(TEXT("An unobstructed alternative is available"),CatrunRestore::PlaceForCollision(*F.Cat,Desired,true))) return false;
	TestFalse(TEXT("Restoration does not take the first fallback through the custom-channel wall"),
		F.SweepCapsule(Hit,Origin,F.Cat->GetActorLocation(),Params));
	TestTrue(TEXT("The replacement restore location is clear"),CatrunRestore::IsPlacementClear(*F.Cat,F.Cat->GetActorTransform()));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunBasketCandidateRegressionTest, "Catrun.Basket.CandidateInputAndCollision",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunBasketCandidateRegressionTest::RunTest(const FString&)
{
 auto* Settings=UCatrunUserSettings::GetCatrunUserSettings();
 if (!TestNotNull(TEXT("Settings"),Settings)) return false;
 const auto Saved=Settings->GetKeyboardBindings();
 struct FRestore { UCatrunUserSettings* S; FCatrunKeyboardBindings B; ~FRestore(){FText E;S->SetKeyboardBindings(B,E);} } Restore{Settings,Saved};
 FText Error; Settings->SetKeyboardBindings(FCatrunKeyboardBindings(),Error);
 FBasketCollisionFixture F;
 FMinimalViewInfo View; View.Rotation=FRotator(-55,0,0); F.PC->PlayerCameraManager->SetCameraCachePOV(View);
 F.Basket->OpenDirectionLocal=FVector(1,0,0);
 F.Basket->TryOccupy(F.Cat); F.Actions->EnterBasket(F.Basket,FVector(82,0,26)); F.Actions->FinishEnter();
 TestTrue(TEXT("No exit is selected before a deliberate direction input"),F.Actions->ExitWorldDirection.IsNearlyZero() && !F.Actions->CanExit);
 auto Release=[&]{F.Keys({});F.Actions->UpdateExitCandidate(true);};
 for (float Yaw : {-135.f,17.f,83.f})
 {
  View.Rotation=FRotator(-55,Yaw,0);F.PC->PlayerCameraManager->SetCameraCachePOV(View);
  F.Basket->SetActorRotation(FRotator(0,Yaw+23,0));
  const FKey Keys[]={EKeys::W,EKeys::D,EKeys::S,EKeys::A};
  const FVector2D Inputs[]={FVector2D(1,0),FVector2D(0,1),FVector2D(-1,0),FVector2D(0,-1)};
  for (int32 I=0;I<4;++I)
  {
   Release();F.Keys({Keys[I]});F.Actions->UpdateExitCandidate(true);
   const FVector Expected=CatrunBasket::MovementDirection(Inputs[I],View.Rotation);
   TestTrue(TEXT("WASD follows camera walking axes even at non-45-degree yaw and rotated basket"),F.Actions->ExitWorldDirection.Equals(Expected,.001));
   TestTrue(TEXT("Clear requested direction is usable"),F.Actions->CanExit);
   TestFalse(TEXT("Holding unchanged key does not repeat collision queries"),F.Actions->UpdateExitCandidate(false));
   F.Actions->UpdatePreview();
   TestTrue(TEXT("Only one ring and one arc are rendered"),F.Actions->ExitPreview && F.Actions->ExitPreview->GetInstanceCount()==48);
  }
  Release();F.Keys({EKeys::W,EKeys::D});F.Actions->UpdateExitCandidate(true);
  TestTrue(TEXT("Diagonal is the same normalized sum used for normal walking"),F.Actions->ExitWorldDirection.Equals(CatrunBasket::MovementDirection(FVector2D(1,1),View.Rotation),.001));
 }
 Release();const FVector Previous=F.Actions->ExitWorldDirection;
 TestFalse(TEXT("Released selection stays cached"),F.Actions->UpdateExitCandidate(false));
 auto Remap=FCatrunKeyboardBindings();Remap.Keys[0]=EKeys::I;Remap.Keys[1]=EKeys::K;Remap.Keys[2]=EKeys::J;Remap.Keys[3]=EKeys::L;
 TestTrue(TEXT("Bindings can be remapped"),Settings->SetKeyboardBindings(Remap,Error));
 F.Keys({EKeys::D});F.Actions->UpdateExitCandidate(true);
 TestTrue(TEXT("Old right key cannot change direction"),F.Actions->ExitWorldDirection.Equals(Previous,.001));
 Release();F.Keys({EKeys::L});F.Actions->UpdateExitCandidate(true);
 TestTrue(TEXT("Rebound right key follows normal walking right"),F.Actions->ExitWorldDirection.Equals(CatrunBasket::MovementDirection(FVector2D(0,1),View.Rotation),.001));
 Release();const FVector Blocked=F.Actions->ExitWorldDirection;
 auto* Blocker=F.Box(Blocked*41+FVector(0,0,26),FVector(3,3,24));
 F.Actions->ExitBasket();
 TestEqual(TEXT("Confirm rechecks blocker without an unexpected jump"),F.Actions->BasketPhase,ECatrunBasketPhase::Hidden);
 TestTrue(TEXT("A choice that closed is remembered but no longer offered; no automatic alternative"),!F.Actions->CanExit && F.Actions->ExitWorldDirection.Equals(Blocked,.001));
 TestFalse(TEXT("Rebound right key is no longer an offered option"),F.Actions->IsExitInputAvailable(FVector2D(0,1)));
 TestTrue(TEXT("A closed choice draws no guide (never a red path)"),!F.Actions->ExitPreview || !F.Actions->ExitPreview->IsVisible());
 F.Actions->TickComponent(.3f,LEVELTICK_All,nullptr);
 TestTrue(TEXT("Background check never redirects the player"),F.Actions->ExitWorldDirection.Equals(Blocked,.001));
 Blocker->Destroy();F.Actions->UpdateExitCandidate(true);
 TestTrue(TEXT("Same requested exit opens when obstruction is removed"),F.Actions->CanExit && F.Actions->ExitWorldDirection.Equals(Blocked,.001));
 F.Floor->Destroy();F.Actions->UpdateExitCandidate(true);
 TestTrue(TEXT("No floor blocks selected exit without redirecting it"),!F.Actions->CanExit && F.Actions->ExitWorldDirection.Equals(Blocked,.001));
 TestFalse(TEXT("Without any floor no option is offered"),F.Actions->HasAnyExitOption());
 F.Actions->ExitBasket();TestEqual(TEXT("Unsupported selection keeps cat hidden"),F.Actions->BasketPhase,ECatrunBasketPhase::Hidden);
 F.Actions->AbortBasket();return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunBasketRestoreRegressionTest, "Catrun.Basket.ExactLandingAndCancellation",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunBasketRestoreRegressionTest::RunTest(const FString&)
{
	FBasketCollisionFixture F;
	auto Enter = [&]
	{
		F.Basket->TryOccupy(F.Cat);
		F.Actions->EnterBasket(F.Basket,FVector(82,0,26));
		F.Actions->FinishEnter();
	};
	Enter();
	TestEqual(TEXT("Fixture captures the explicitly chosen post-possession movement mode"), F.Actions->SavedMovementMode, uint8(MOVE_Flying));
	const FVector Landing(-82,0,26);
	F.Actions->ExitWorldDirection = FVector(-1,0,0);
	F.Keys({});
	// Transit intentionally ignores basket presentation, but restoration must still use the actual capsule profile.
	auto* Body = F.Box(Landing,FVector(10,25,24));
	F.Basket->ExternalBody = Body;
	TestTrue(TEXT("Basket-body transit exemption is characterized"), F.Actions->IsExitPathClear(F.Basket->GetHiddenLocation(),Landing));
	F.Actions->UpdateExitCandidate(true);
	TestFalse(TEXT("Persistent external body blocks candidate before preview or animation"), F.Actions->CanExit);
	F.Actions->ExitBasket();
	TestEqual(TEXT("Persistent external body prevents normal exit confirmation"), F.Actions->BasketPhase, ECatrunBasketPhase::Hidden);
	TestFalse(TEXT("Rejected confirmation does not become busy"), F.Actions->Busy);
	Body->Destroy();
	F.Basket->ExternalBody = nullptr;
	F.Actions->UpdateExitCandidate(true);
	TestTrue(TEXT("Removing external body restores candidate availability"), F.Actions->CanExit);
	F.Actions->ExitWorldDirection = FVector(-1,0,0);
	F.Actions->ExitBasket();
	TestEqual(TEXT("Normal confirmation starts after blocker removal"), F.Actions->BasketPhase, ECatrunBasketPhase::Exiting);
	// The same obstruction arriving after confirmation must still be rejected at completion.
	Body = F.Box(Landing,FVector(10,25,24));
	F.Basket->ExternalBody = Body;
	F.Actions->FinishExit();
	TestEqual(TEXT("A landing blocked for collision restoration returns hidden without a nearby unpreviewed exit"), F.Actions->BasketPhase, ECatrunBasketPhase::Hidden);
	TestTrue(TEXT("Hidden fallback returns to basket origin"), F.Cat->GetActorLocation().Equals(F.Basket->GetHiddenLocation()));
	TestFalse(TEXT("Hidden fallback keeps collision disabled"), F.Cat->GetActorEnableCollision());
	TestTrue(TEXT("Hidden fallback retains occupancy"), F.Basket->Occupied);
	Body->Destroy();
	F.Basket->ExternalBody = nullptr;
	F.Cat->SetActorLocation(Landing);
	F.Actions->BasketPhase = ECatrunBasketPhase::Exiting;
	F.Actions->Busy = true;
	auto* LateBlocker = F.Box(FVector(-41,0,26), FVector(2,25,24));
	F.Actions->FinishExit();
	TestEqual(TEXT("Late transit blocker preserves hidden fallback"), F.Actions->BasketPhase, ECatrunBasketPhase::Hidden);
	LateBlocker->Destroy();
	F.Cat->SetActorLocation(Landing);
	F.Actions->BasketPhase = ECatrunBasketPhase::Exiting;
	F.Actions->FinishExit();
	TestEqual(TEXT("Clear exit completes"), F.Actions->BasketPhase, ECatrunBasketPhase::Outside);
	TestTrue(TEXT("Accepted exact landing is committed unchanged"), F.Cat->GetActorLocation().Equals(Landing,.001));
	TestTrue(TEXT("Clear exit restores collision"), F.Cat->GetActorEnableCollision());
	TestEqual(TEXT("Clear exit restores saved movement mode"), F.Cat->GetCharacterMovement()->MovementMode, TEnumAsByte<EMovementMode>(MOVE_Flying));
	TestFalse(TEXT("Clear exit releases occupancy"), F.Basket->Occupied);
	const FTransform Entry = F.Cat->GetActorTransform();
	Enter();
	F.Actions->AbortBasket();
	TestTrue(TEXT("Cancellation commits the original clear entry"), F.Cat->GetActorTransform().Equals(Entry,.001));
	TestTrue(TEXT("Cancellation restores collision"), F.Cat->GetActorEnableCollision());
	TestEqual(TEXT("Cancellation clears phase"), F.Actions->BasketPhase, ECatrunBasketPhase::Outside);
	TestFalse(TEXT("Cancellation releases occupancy"), F.Basket->Occupied);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunBasketDestroyedInputTest, "Catrun.Basket.DestroyedBasketBeforeExitInput",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunBasketDestroyedInputTest::RunTest(const FString&)
{
	FBasketCollisionFixture F;
	const FTransform Entry=F.Cat->GetActorTransform();
	F.Basket->TryOccupy(F.Cat);
	F.Actions->EnterBasket(F.Basket,FVector(82,0,26));
	F.Actions->FinishEnter();
	F.Basket->Destroy();
	// Input can precede the component tick that normally notices destruction.
	F.Actions->TryInteract();
	TestEqual(TEXT("Removed basket cancels safely on F"),F.Actions->BasketPhase,ECatrunBasketPhase::Outside);
	TestFalse(TEXT("Cancellation clears hidden and busy flags"),F.Actions->IsHidden || F.Actions->Busy);
	TestTrue(TEXT("Original clear location and collision are restored"),F.Cat->GetActorTransform().Equals(Entry,.001) && F.Cat->GetActorEnableCollision());
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunBasketLateLandingSupportTest, "Catrun.Basket.ExitRechecksExactLandingSupport",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunBasketLateLandingSupportTest::RunTest(const FString&)
{
	FBasketCollisionFixture F;
	const FVector Origin(0,0,26), Landing(-82,0,26);
	const FVector Extent(28,100,10);
	F.Floor->Destroy();
	F.Box(FVector(0,0,-10),Extent);
	auto* LandingFloor = F.Box(FVector(-82,0,-10),Extent);
	F.Basket->OpenDirectionLocal = FVector(-1,0,0);
	F.Keys({});
	F.Basket->TryOccupy(F.Cat);
	F.Actions->EnterBasket(F.Basket,FVector(82,0,26));
	F.Actions->FinishEnter();
	F.Actions->ExitWorldDirection=FVector(-1,0,0);
	auto StartExit = [&]
	{
		F.Actions->ExitBasket();
		return TestTrue(TEXT("Confirmation commits the original exact landing"),
			F.Actions->BasketPhase==ECatrunBasketPhase::Exiting && F.Cat->GetActorLocation().Equals(Landing,.01));
	};
	if (!StartExit()) return false;
	LandingFloor->Destroy();
	F.Actions->FinishExit();
	if (!TestEqual(TEXT("Removing only the selected landing floor returns the cat to Hidden"),
		F.Actions->BasketPhase,ECatrunBasketPhase::Hidden)) return false;
	TestTrue(TEXT("Unsupported exit keeps the same basket reserved and returns to its origin"),
		F.Basket->Occupied && F.Actions->IsHidden && F.Cat->GetActorLocation().Equals(Origin,.01));
	TestFalse(TEXT("Unsupported exit keeps collision disabled"),F.Cat->GetActorEnableCollision());
	TestFalse(TEXT("Unsupported exit leaves no visible guide"),F.Actions->ExitPreview && F.Actions->ExitPreview->IsVisible());
	LandingFloor = F.Box(FVector(-82,0,-10),Extent);
	if (!StartExit()) return false;
	LandingFloor->SetActorLocation(FVector(-82,0,-14));
	F.Actions->FinishExit();
	if (!TestEqual(TEXT("A different landing height cannot complete the original exit"),
		F.Actions->BasketPhase,ECatrunBasketPhase::Hidden)) return false;
	TestTrue(TEXT("Changed support never moves the cat to an unpreviewed landing"),F.Cat->GetActorLocation().Equals(Origin,.01));
	LandingFloor->SetActorLocation(FVector(-82,0,-10));
	if (!StartExit()) return false;
	F.Actions->FinishExit();
	TestEqual(TEXT("Restored support allows the exact original exit"),F.Actions->BasketPhase,ECatrunBasketPhase::Outside);
	TestTrue(TEXT("Successful exit restores collision and preserves the accepted landing"),
		F.Cat->GetActorEnableCollision() && F.Cat->GetActorLocation().Equals(Landing,.01));
	TestFalse(TEXT("Successful exit releases the basket"),F.Basket->Occupied);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FBasketArcTest, "Catrun.Basket.ArcEndpoints",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FBasketArcTest::RunTest(const FString&)
{
	const FVector A(0,0,58), B(82,0,3);
	TestTrue(TEXT("Arc begins above the basket"), CatrunBasket::ArcPoint(A,B,90,0).Equals(A));
	TestTrue(TEXT("Arc ends at landing circle"), CatrunBasket::ArcPoint(A,B,90,1).Equals(B));
	TestTrue(TEXT("Middle rises above both endpoints"), CatrunBasket::ArcPoint(A,B,90,.5).Z>A.Z);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FBasketConfiguredDirectionTest, "Catrun.Basket.ExplicitDirectionOverridesCloth",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FBasketConfiguredDirectionTest::RunTest(const FString&)
{
	// 사용자 맵을 건드리지 않는 임시 월드에서 실제 바구니의 출구 계산을 검사한다.
	const UWorld::InitializationValues Settings = UWorld::InitializationValues().AllowAudioPlayback(false)
		.CreatePhysicsScene(false).CreateNavigation(false).CreateAISystem(false);
	UWorld* World = UWorld::CreateWorld(EWorldType::Game, false, NAME_None, nullptr, true,
		ERHIFeatureLevel::Num, &Settings);
	ACatrunHideBasket* Basket = World->SpawnActor<ACatrunHideBasket>();
	if (!TestNotNull(TEXT("Basket spawns"), Basket))
	{
		World->DestroyWorld(false);
		return false;
	}
	USceneComponent* Root = NewObject<USceneComponent>(Basket);
	Basket->SetRootComponent(Root);
	Root->RegisterComponent();
	USkeletalMesh* Mesh = LoadObject<USkeletalMesh>(nullptr,
		TEXT("/Game/Environment/Shared/Castle/Props/Hiding/HideBasket/Meshes/SK_HideBasket_Cloth.SK_HideBasket_Cloth"));
	TestNotNull(TEXT("Basket cloth asset loads"), Mesh);
	USkeletalMeshComponent* Cloth = NewObject<USkeletalMeshComponent>(Basket);
	Cloth->SetSkeletalMesh(Mesh);
	Basket->ExternalCloth = Cloth;
	Basket->OpenDirectionLocal = FVector(-1, 1, 0);
	const FVector ExpectedFront = FVector(-1, 1, 0).GetSafeNormal2D();
	for (float ClothYaw : {0.f, 90.f, 180.f, 270.f})
	{
		Cloth->SetWorldRotation(FRotator(0, ClothYaw, 0));
		TestTrue(TEXT("Explicit front does not follow the cloth bones or rotation"),
			Basket->GetOpenDirection().Equals(ExpectedFront, .001));
	}
	// Legacy front metadata remains readable; it no longer forbids any approach side.
	const bool Allowed[8] = {true, true, true, true, true, true, true, true};
	for (int32 Sector = 0; Sector < 8; ++Sector)
	{
		const FVector Direction = FRotator(0, -135 + Sector * 45.f, 0).Vector();
		TestEqual(FString::Printf(TEXT("Storage basket input sector %d"), Sector),
			CatrunBasket::IsDirectionAllowed(Direction, Basket->GetOpenDirection(), -135), Allowed[Sector]);
	}
	const FVector South = FRotator(0, 45, 0).Vector();
	Basket->SetActorRotation(FRotator(0, 90, 0));
	Basket->SetActorScale3D(FVector(2, 3, 1));
	TestTrue(TEXT("Rotating the basket rotates its configured front; size does not distort it"),
		Basket->GetOpenDirection().Equals(FVector(-1, -1, 0).GetSafeNormal2D(), .001));
	Basket->OpenDirectionLocal = FVector::ZeroVector;
	TestTrue(TEXT("An unset legacy opening does not prohibit a physical direction"),
		CatrunBasket::IsDirectionAllowed(South, Basket->GetOpenDirection(), -135));
	World->DestroyWorld(false);
	return true;
}

namespace
{
	void PressExitOption(FBasketCollisionFixture& F, const FVector2D& Input)
	{
		TArray<FKey> Pressed;
		if (Input.X>.5) Pressed.Add(UCatrunInputBindings::GetEffectiveKey(ECatrunInputSlot::Forward));
		if (Input.X<-.5) Pressed.Add(UCatrunInputBindings::GetEffectiveKey(ECatrunInputSlot::Back));
		if (Input.Y>.5) Pressed.Add(UCatrunInputBindings::GetEffectiveKey(ECatrunInputSlot::Right));
		if (Input.Y<-.5) Pressed.Add(UCatrunInputBindings::GetEffectiveKey(ECatrunInputSlot::Left));
		F.PC->PlayerInput->FlushPressedKeys();
		for (const FKey& Key : Pressed)
			F.PC->PlayerInput->InputKey(FInputKeyEventArgs(nullptr, INPUTDEVICEID_NONE, Key, IE_Pressed, 1.f, false, 0));
		F.PC->PlayerInput->ProcessInputStack(TArray<UInputComponent*>(), .016f, false);
	}
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunBasketBlockedOptionsHiddenTest, "Catrun.Basket.BlockedExitOptionsAreNotOffered",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunBasketBlockedOptionsHiddenTest::RunTest(const FString&)
{
	auto* Settings=UCatrunUserSettings::GetCatrunUserSettings();
	if (!TestNotNull(TEXT("Settings"),Settings)) return false;
	struct FRestore { UCatrunUserSettings* S; FCatrunKeyboardBindings B; ~FRestore(){FText E;S->SetKeyboardBindings(B,E);} } Restore{Settings,Settings->GetKeyboardBindings()};
	FText Error; Settings->SetKeyboardBindings(FCatrunKeyboardBindings(),Error);
	{
		// Camera yaw 0: forward = +X, right = +Y.
		FBasketCollisionFixture F;
		FMinimalViewInfo View; View.Rotation=FRotator(-55,0,0); F.PC->PlayerCameraManager->SetCameraCachePOV(View);
		F.Basket->OpenDirectionLocal=FVector(1,0,0);
		// Forward (+X) is walled off; right (+Y) has no floor; back and left stay open.
		F.Floor->Destroy();
		F.Floor=F.Box(FVector(0,-230,-10),FVector(500,270,10));
		F.Box(FVector(41,0,26),FVector(2,30,24));
		const FVector Entry(0,-82,26);
		auto Enter=[&]
		{
			F.Basket->TryOccupy(F.Cat);
			F.Actions->EnterBasket(F.Basket,Entry);
			PressExitOption(F,FVector2D::ZeroVector);
			F.Actions->FinishEnter();
		};
		Enter();
		if (!TestEqual(TEXT("Fixture enters the basket"),F.Actions->BasketPhase,ECatrunBasketPhase::Hidden)) return false;
		TestFalse(TEXT("Wall-blocked forward is not offered"),F.Actions->IsExitInputAvailable(FVector2D(1,0)));
		TestFalse(TEXT("Floorless right is not offered"),F.Actions->IsExitInputAvailable(FVector2D(0,1)));
		TestTrue(TEXT("Open back is offered"),F.Actions->IsExitInputAvailable(FVector2D(-1,0)));
		TestTrue(TEXT("Open left is offered"),F.Actions->IsExitInputAvailable(FVector2D(0,-1)));
		FHitResult Hit;
		const FCollisionQueryParams Params(SCENE_QUERY_STAT(BasketBlockedOptionFixture),false,F.Cat);
		TestTrue(TEXT("Forward really is blocked for the actual capsule"),F.SweepCapsule(Hit,FVector(0,0,26),FVector(82,0,26),Params));
		for (int32 Slot=0; Slot<CatrunBasket::ExitOptionCount; ++Slot)
		{
			const FVector2D Input=CatrunBasket::ExitOptionInput(Slot);
			const FVector Expected=CatrunBasket::MovementDirection(Input,View.Rotation);
			if (F.Actions->BasketPhase!=ECatrunBasketPhase::Hidden) Enter();
			const bool bOffered=F.Actions->IsExitInputAvailable(Input);
			PressExitOption(F,Input);
			F.Actions->UpdateExitCandidate(true);
			F.Actions->UpdatePreview();
			const FString Label=FString::Printf(TEXT("option %d (%.0f,%.0f)"),Slot,Input.X,Input.Y);
			if (!bOffered)
			{
				TestTrue(FString::Printf(TEXT("Blocked %s cannot be selected"),*Label),F.Actions->ExitWorldDirection.IsNearlyZero() && !F.Actions->CanExit);
				TestTrue(FString::Printf(TEXT("Blocked %s draws no guide"),*Label),!F.Actions->ExitPreview || !F.Actions->ExitPreview->IsVisible());
				F.Actions->ExitBasket();
				TestEqual(FString::Printf(TEXT("F on blocked %s keeps the cat hidden"),*Label),F.Actions->BasketPhase,ECatrunBasketPhase::Hidden);
				continue;
			}
			TestTrue(FString::Printf(TEXT("Offered %s selects the camera-relative walking direction"),*Label),
				F.Actions->ExitWorldDirection.Equals(Expected,.001) && F.Actions->CanExit);
			TestTrue(FString::Printf(TEXT("Offered %s draws its single guide"),*Label),
				F.Actions->ExitPreview && F.Actions->ExitPreview->IsVisible() && F.Actions->ExitPreview->GetInstanceCount()==48);
			const FVector Landing=F.Actions->ExitWorldLocation;
			F.Actions->ExitBasket();
			if (!TestEqual(FString::Printf(TEXT("F on offered %s starts the exit"),*Label),F.Actions->BasketPhase,ECatrunBasketPhase::Exiting)) continue;
			F.Actions->FinishExit();
			TestEqual(FString::Printf(TEXT("Offered %s completes the exit"),*Label),F.Actions->BasketPhase,ECatrunBasketPhase::Outside);
			TestTrue(FString::Printf(TEXT("Offered %s lands exactly where it was shown with collision restored"),*Label),
				F.Cat->GetActorLocation().Equals(Landing,.01) && F.Cat->GetActorEnableCollision() && !F.Basket->Occupied);
		}
		// An offered choice that closes later disappears instead of turning red, then returns.
		if (F.Actions->BasketPhase!=ECatrunBasketPhase::Hidden) Enter();
		PressExitOption(F,FVector2D(0,-1));
		F.Actions->UpdateExitCandidate(true);
		TestTrue(TEXT("Left is selected while open"),F.Actions->CanExit);
		auto* Armor=F.Box(FVector(0,-41,26),FVector(30,2,24));
		PressExitOption(F,FVector2D::ZeroVector);
		F.Actions->UpdateExitCandidate(true);
		F.Actions->UpdatePreview();
		TestTrue(TEXT("A newly blocked choice is withdrawn from the options"),!F.Actions->CanExit && !F.Actions->IsExitInputAvailable(FVector2D(0,-1)));
		TestTrue(TEXT("A newly blocked choice draws no guide"),!F.Actions->ExitPreview || !F.Actions->ExitPreview->IsVisible());
		F.Actions->ExitBasket();
		TestEqual(TEXT("F after the choice closed keeps the cat hidden"),F.Actions->BasketPhase,ECatrunBasketPhase::Hidden);
		Armor->Destroy();
		F.Actions->UpdateExitCandidate(true);
		TestTrue(TEXT("The remembered choice is offered again once clear"),F.Actions->CanExit && F.Actions->IsExitInputAvailable(FVector2D(0,-1)));
		F.Actions->AbortBasket();
	}
	{
		// Every direction blocked: the cat stays inside and no option exists.
		FBasketCollisionFixture F;
		FMinimalViewInfo View; View.Rotation=FRotator(-55,0,0); F.PC->PlayerCameraManager->SetCameraCachePOV(View);
		auto* East=F.Box(FVector(41,0,26),FVector(2,60,24));
		F.Box(FVector(-41,0,26),FVector(2,60,24));
		F.Box(FVector(0,41,26),FVector(60,2,24));
		F.Box(FVector(0,-41,26),FVector(60,2,24));
		F.Basket->TryOccupy(F.Cat);
		F.Actions->EnterBasket(F.Basket,FVector(82,0,26));
		PressExitOption(F,FVector2D::ZeroVector);
		F.Actions->FinishEnter();
		TestFalse(TEXT("A fully enclosed basket offers no exit option"),F.Actions->HasAnyExitOption());
		for (int32 Slot=0; Slot<CatrunBasket::ExitOptionCount; ++Slot)
		{
			PressExitOption(F,CatrunBasket::ExitOptionInput(Slot));
			F.Actions->UpdateExitCandidate(true);
			F.Actions->UpdatePreview();
			TestTrue(TEXT("No key selects an exit when all are blocked"),F.Actions->ExitWorldDirection.IsNearlyZero() && !F.Actions->CanExit);
			TestTrue(TEXT("No guide is drawn when all are blocked"),!F.Actions->ExitPreview || !F.Actions->ExitPreview->IsVisible());
			F.Actions->ExitBasket();
			TestEqual(TEXT("F keeps the cat hidden when all are blocked"),F.Actions->BasketPhase,ECatrunBasketPhase::Hidden);
		}
		TestTrue(TEXT("Enclosed cat stays at the hidden point with collision off and the basket reserved"),
			F.Cat->GetActorLocation().Equals(F.Basket->GetHiddenLocation(),.01) && !F.Cat->GetActorEnableCollision()
			&& F.Basket->Occupied && F.Actions->IsHidden && !F.Actions->Busy);
		// Holding a blocked key does nothing until that side opens, then it becomes the choice.
		PressExitOption(F,FVector2D(1,0));
		East->Destroy();
		F.Actions->UpdateExitCandidate(true);
		TestTrue(TEXT("Opening one side offers exactly that option"),F.Actions->HasAnyExitOption()
			&& F.Actions->IsExitInputAvailable(FVector2D(1,0)) && !F.Actions->IsExitInputAvailable(FVector2D(-1,0)));
		TestTrue(TEXT("Held key selects the side once it is open"),F.Actions->CanExit && F.Actions->ExitWorldDirection.Equals(FVector(1,0,0),.001));
		F.Actions->ExitBasket();
		TestEqual(TEXT("The newly offered side exits"),F.Actions->BasketPhase,ECatrunBasketPhase::Exiting);
		F.Actions->FinishExit();
		TestEqual(TEXT("The newly offered side completes"),F.Actions->BasketPhase,ECatrunBasketPhase::Outside);
	}
	return true;
}
#endif
