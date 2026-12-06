#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Grid/CatrunGridData.h"
#include "SoundTypes.h"
#include "SoundGridManager.generated.h"

class ACatrunDoor;
class UCatrunSoundSettings;

DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FOnCatrunSoundEmitted, const FCatrunSoundEvent&, Event, float, Budget);

// A sound that is on its way to a listener. It is delivered when the wave reaches the listener.
USTRUCT()
struct FPendingSound
{
	GENERATED_BODY()

	UPROPERTY()
	TWeakObjectPtr<AActor> Listener;

	UPROPERTY()
	FCatrunSoundEvent Event;

	// Sound budget left at the listener (always > 0).
	UPROPERTY()
	float RemainingBudget = 0.f;

	// Listener clock time (frozen during puzzle suspension) at which the wave arrives.
	double ArrivalTime = 0.0;
};

/**
 * The sound system of a level. Place exactly one in the level and assign DA_SoundSettings.
 *
 * It owns the baked grid and does four things:
 *  1. Bakes the grid from the level geometry (BuildGrid).
 *  2. Spreads a sound over the grid (EmitSound) and announces it (OnSoundEmitted; the ripple blueprints draw the wave).
 *  3. Tells every listener that can hear the sound, at the moment the wave reaches it.
 *  4. Keeps track of doors: closed doors block sound, armors open them.
 *
 * The heavy parts live in separate files: FCatrunGridData (grid), CatrunSoundPropagation
 * (spreading), CatrunArmorPath (armor walking).
 */
UCLASS()
class CATRUN_API ASoundGridManager : public AActor
{
	GENERATED_BODY()

public:
	ASoundGridManager();

	// The manager placed in the level, or nullptr.
	UFUNCTION(BlueprintPure, Category = "Sound", meta = (WorldContext = "WorldContextObject"))
	static ASoundGridManager* Get(const UObject* WorldContextObject);

	// Builds the grid from the level floors and walls. Run it again after moving walls/floors.
	UFUNCTION(CallInEditor, BlueprintCallable, Category = "Sound")
	void BuildGrid();
	/** Read the nine serialized bake fields directly; never rebuilds or refreshes runtime puzzle data. */
	UFUNCTION(CallInEditor, Category = "Sound|Debug")
	FString ExportBakedGridSnapshot() const;

	// Makes a sound. Calculates where it reaches and starts the wave. Listeners are told
	// when the wave arrives at them, not instantly.
	UFUNCTION(BlueprintCallable, Category = "Sound")
	bool EmitSound(const FCatrunSoundEvent& Event);

	// Sound budget left at a location for the latest sound (<= 0 = not reached).
	UFUNCTION(BlueprintPure, Category = "Sound")
	float GetRemainingBudgetAt(const FVector& WorldLocation) const;

	UFUNCTION(BlueprintPure, Category = "Sound")
	bool HasGrid() const { return Grid.IsValid(); }

	/** Open-path distance in cm from ListenerLocation to Location over the grid (walls, closed doors and blockers
	 *  cut it, as for gameplay sound). For effect-sound earshot only: never touches the latest emission's fields.
	 *  -1 = no grid / off the grid; MAX_flt = no path within MaxDistance. Cached per listener cell for 0.25 s. */
	float GetListenerPathDistance(const FVector& ListenerLocation, const FVector& Location, float MaxDistance) const;

	// Actor tag for furniture that fills its floor area up to head height (the Stage2 bookshelves).
	// Sound goes around it like around a wall. ObstacleTag alone never blocks sound.
	// The shape must be at least one grid cell thick.
	static const FName SoundBlockerTag;

	// Called by ACatrunDoor when it opens or closes.
	void NotifyDoorStateChanged(ACatrunDoor* Door);

	// Adds every door that is currently closed to OutDoors.
	void GetClosedDoors(TArray<ACatrunDoor*>& OutDoors) const;

	const FCatrunGridData& GetGrid() const;
	void InvalidatePuzzleObstacles() { bPuzzleObstaclesDirty = true; }

	// Height (world Z, cm) of the floor the grid was built on. The ripple is drawn at this height.
	UFUNCTION(BlueprintPure, Category = "Sound")
	float GetFloorZ() const { return Grid.Origin.Z; }

	// 최신 소리의 그림용 거리와 원래 소리 예산을 읽는다.
	// 끝부분을 부드럽게 그리기 위한 여유 영역도 포함되어 있다.
	const TArray<float>& GetLatestVisualDistances(float& OutBudget) const
	{
		OutBudget = LastBudget;
		return PictureDistance;
	}
	const UCatrunSoundSettings* GetSettings() const { return Settings; }

	UPROPERTY(BlueprintAssignable, Category = "Sound")
	FOnCatrunSoundEmitted OnSoundEmitted;

	/** Travel budget for the player's bell in this level. Zero uses the sound settings asset. */
	UPROPERTY(EditInstanceOnly, BlueprintReadOnly, Category = "Sound|Budget", meta = (ClampMin = "0", Units = "cm"))
	float PlayerBellBudgetOverride = 0.f;

	// Draw the grid (floor cells and wall edges) in the viewport. For checking the bake.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Debug")
	bool bDebugDrawGrid = false;

	// Draw where the ARMOR may walk (viewport and PIE). For finding spots the armor cannot pass.
	//  blue dot   = the armor can stand here
	//  orange dot = floor, but closer than ArmorClearance to a SoundWall/SoundObstacle wall or a statue
	//  red line   = wall edge between two floor cells (sound and armor cannot cross)
	//  no dot     = no SoundFloor under the cell centre (the armor and sound treat it as void)
	// In PIE the console command "catrun.DebugArmorArea 1" shows the same without editing the level.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Debug")
	bool bDebugDrawArmorArea = false;

	// Debug: draw the detection circle of every armor on the floor, even where an armor hides it.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Debug")
	bool bDebugShowArmorDetection = false;

	// Debug: show the current action as a text above every armor ("Walking", "Turning", ...).
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Debug")
	bool bDebugShowArmorLabel = false;

	// Does the candle mark call an armor to the marked cat? Enabled in the playable tutorial.
	// Separate demonstration maps may disable pursuit while keeping the mark visible.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Sound")
	bool bMarkAttractsArmors = true;

	// Add a bell component to the player's pawn automatically, so the player blueprint
	// does not have to be edited.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Sound")
	bool bAutoAttachBell = true;

protected:
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual bool ShouldTickIfViewportsOnly() const override { return bDebugDrawGrid || bDebugDrawArmorArea; }

	// Settings asset (DA_SoundSettings). Default values are used when empty.
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Sound")
	TObjectPtr<UCatrunSoundSettings> Settings;

private:
	friend class FCatrunSuspendedSoundDeliveryTest;
	// No TTL/coalescing: retain notifications, drain stably with a shared per-tick budget.
	double ListenerClock = 0.0;
	int32 DeliveryBudget = 32;
	bool bDeliveringSounds = false;
	void RefreshPuzzleObstacles() const;
	mutable bool bPuzzleObstaclesDirty = true;
	void RefreshDoorGates();
	// Sound can be made or heard in this cell. Doors are not considered here.
	bool IsSoundCell(int32 Cell) const;
	void DeliverPendingSounds();
	void AttachBellToPlayer();
	void DebugDrawGrid() const;
	void DebugDrawArmorArea() const;

	// The baked grid, saved with the level.
	UPROPERTY()
	mutable FCatrunGridData Grid;

	UPROPERTY(Transient)
	TArray<FPendingSound> PendingSounds;

	// Path length from the latest sound to every cell (CatrunSoundPropagation::Unreached = not reached).
	TArray<float> LastDistance;
	TArray<float> PictureDistance; // like LastDistance, but reaches a little further (for the picture)
	float LastBudget = 0.f;

	// Number of closed doors and sound-blocking furniture covering each cell. > 0 blocks sound.
	TArray<uint8> ClosedGateCells;
	mutable TArray<float> ListenerField;
	mutable int32 ListenerFieldCell = INDEX_NONE;
	mutable float ListenerFieldBudget = 0.f;
	mutable double ListenerFieldTime = -1.0;
	// 1 = covered by furniture with SoundBlockerTag. The armor path does not use this.
	TArray<uint8> SoundBlockerCells;
	TMap<TWeakObjectPtr<ACatrunDoor>, TArray<int32>> DoorCells;

	bool bBellAttached = false;
};
