#include "CatrunEndingDirector.h"
#include "CatrunCinematicFlowComponent.h"
#include "CatrunEndingChoiceComponent.h"
#include "CatrunEndingSequenceComponent.h"
#include "Components/BoxComponent.h"
#include "Components/SceneComponent.h"
#include "UI/CatrunEpilogueWidget.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Character.h"
#include "Kismet/GameplayStatics.h"
#include "TimerManager.h"

ACatrunEndingDirector::ACatrunEndingDirector()
{
    PrimaryActorTick.bCanEverTick=false;
    RootComponent=CreateDefaultSubobject<USceneComponent>(TEXT("EndingRoot"));
    Flow=CreateDefaultSubobject<UCatrunCinematicFlowComponent>(TEXT("EndingFlow"));
    Choice=CreateDefaultSubobject<UCatrunEndingChoiceComponent>(TEXT("EndingChoice"));
    Sequences=CreateDefaultSubobject<UCatrunEndingSequenceComponent>(TEXT("EndingSequences"));
    LeaveVolume=CreateDefaultSubobject<UBoxComponent>(TEXT("LeaveVolume"));
    StayVolume=CreateDefaultSubobject<UBoxComponent>(TEXT("StayVolume"));
    SanctuaryVolume=CreateDefaultSubobject<UBoxComponent>(TEXT("SanctuaryVolume"));
    SanctuaryVolume->SetupAttachment(RootComponent);
    SanctuaryVolume->SetBoxExtent(FVector(100,100,200));
    SanctuaryVolume->SetCollisionEnabled(ECollisionEnabled::NoCollision);
    SanctuaryVolume->SetGenerateOverlapEvents(false);
    SanctuaryVolume->SetCanEverAffectNavigation(false);
    SanctuaryVolume->SetHiddenInGame(true);
    for (auto* Box : {LeaveVolume.Get(),StayVolume.Get()})
    {
        Box->SetupAttachment(RootComponent);
        Box->SetBoxExtent(FVector(30,15,50));
        Box->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
        Box->SetCollisionObjectType(ECC_WorldDynamic);
        Box->SetCollisionResponseToAllChannels(ECR_Ignore);
        Box->SetCollisionResponseToChannel(ECC_Pawn,ECR_Overlap);
        Box->SetGenerateOverlapEvents(true);
        Box->SetCanEverAffectNavigation(false);
        Box->SetHiddenInGame(true);
    }
    LeaveVolume->SetRelativeLocation(FVector(0,-300,30));
    StayVolume->SetRelativeLocation(FVector(0,300,30));
    Sequences->Flow=Flow;Sequences->Choice=Choice;
    Sequences->LeaveBox=LeaveVolume;Sequences->StayBox=StayVolume;
}
bool ACatrunEndingDirector::ContainsSanctuaryPoint(FVector Point) const
{
    return bEnableSanctuary && SanctuaryVolume && !IsActorBeingDestroyed()
        && FBox(-SanctuaryVolume->GetUnscaledBoxExtent(),SanctuaryVolume->GetUnscaledBoxExtent())
            .IsInsideOrOn(SanctuaryVolume->GetComponentTransform().InverseTransformPosition(Point));
}
bool ACatrunEndingDirector::IsPlayerInSanctuary(const UObject* Context)
{
    UWorld* World=GEngine?GEngine->GetWorldFromContextObject(Context,EGetWorldErrorMode::ReturnNull):nullptr;
    if (!World || !World->IsGameWorld() || World->bIsTearingDown)return false;
    const auto* Player=UGameplayStatics::GetPlayerPawn(World,0);
    if (!IsValid(Player))return false;
    for (TActorIterator<ACatrunEndingDirector> It(World);It;++It)
        if (It->bEnableSanctuary && !It->IsActorBeingDestroyed()
            && (It->ContainsSanctuaryPoint(Player->GetActorLocation())
                || (It->Flow && It->Flow->GetPhase()!=ECatrunCinematicPhase::Idle)))return true;
    return false;
}
bool ACatrunEndingDirector::DoesArmorPathEnterSanctuary(const UObject* Context,const FVector& Start,const FVector& End,float Clearance)
{
    UWorld* World=GEngine?GEngine->GetWorldFromContextObject(Context,EGetWorldErrorMode::ReturnNull):nullptr;
    if (!World || !World->IsGameWorld() || World->bIsTearingDown)return false;
    for (TActorIterator<ACatrunEndingDirector> It(World);It;++It)
    {
        if (!It->bEnableSanctuary || It->IsActorBeingDestroyed() || !It->SanctuaryVolume)continue;
        const FTransform& Transform=It->SanctuaryVolume->GetComponentTransform();
        const FVector Scale=Transform.GetScale3D().GetAbs().ComponentMax(FVector(UE_SMALL_NUMBER));
        const FVector Extent=It->SanctuaryVolume->GetUnscaledBoxExtent()+FVector(FMath::Max(0.f,Clearance))/Scale;
        const FBox Box(-Extent,Extent);
        const FVector LocalStart=Transform.InverseTransformPosition(Start),LocalEnd=Transform.InverseTransformPosition(End);
        if (Box.IsInsideOrOn(LocalStart) || Box.IsInsideOrOn(LocalEnd)
            || FMath::LineBoxIntersection(Box,LocalStart,LocalEnd,LocalEnd-LocalStart))return true;
    }
    return false;
}
ACatrunEndingDirector* ACatrunEndingDirector::SpawnRuntime(UObject* Context)
{
    UWorld* World=GEngine?GEngine->GetWorldFromContextObject(Context,EGetWorldErrorMode::ReturnNull):nullptr;
    return World && World->IsGameWorld()?World->SpawnActor<ACatrunEndingDirector>():nullptr;
}
void ACatrunEndingDirector::BeginPlay()
{
    Super::BeginPlay();
    if (bArmOnBeginPlay)
        GetWorldTimerManager().SetTimer(ArmTimer,this,&ThisClass::TryArmLocalPlayer,.1f,true);
}
void ACatrunEndingDirector::TryArmLocalPlayer()
{
    auto* Player=UGameplayStatics::GetPlayerCharacter(this,0);
    if (!Player || !Player->GetController())return;
    GetWorldTimerManager().ClearTimer(ArmTimer);
    FText Failure;
    if (!ArmConfiguredEnding(Player,Failure))
        UE_LOG(LogTemp,Error,TEXT("Ending director could not arm: %s"),*Failure.ToString());
}
void ACatrunEndingDirector::EndPlay(const EEndPlayReason::Type Reason)
{
    GetWorldTimerManager().ClearTimer(ArmTimer);
    if (Epilogue){Epilogue->RemoveFromParent();Epilogue=nullptr;}
    Super::EndPlay(Reason);
}
bool ACatrunEndingDirector::ArmConfiguredEnding(ACharacter* Player,FText& Failure)
{
    const auto* Defaults=EpilogueClass?EpilogueClass->GetDefaultObject<UCatrunEpilogueWidget>():nullptr;
    if (!Defaults || !Defaults->ValidateContent(ECatrunEnding::Leave,Failure) || !Defaults->ValidateContent(ECatrunEnding::Stay,Failure))
    {if (Failure.IsEmpty())Failure=FText::FromString(TEXT("Configure the real epilogue content before arming."));return false;}
    Sequences->OnEpilogueRequested.AddUniqueDynamic(this,&ThisClass::PresentEpilogue);
    if (Sequences->ArmForFinalGate(Player,Failure))return true;
    Sequences->OnEpilogueRequested.RemoveDynamic(this,&ThisClass::PresentEpilogue);return false;
}
void ACatrunEndingDirector::PresentEpilogue(int32 PlaybackId,ECatrunEnding Ending)
{
    if (Epilogue || !EpilogueClass)return;
    auto* PC=UGameplayStatics::GetPlayerController(this,0);
    Epilogue=CreateWidget<UCatrunEpilogueWidget>(PC,EpilogueClass);
    if (!Epilogue){Flow->AbortEnding();return;}
    Epilogue->AddToViewport(1000);
    FText Failure;
    if (!Epilogue->StartEpilogue(Flow,PlaybackId,Ending,Failure))
    {UE_LOG(LogTemp,Error,TEXT("Ending epilogue: %s"),*Failure.ToString());Epilogue->RemoveFromParent();Epilogue=nullptr;Flow->AbortEnding();}
}
