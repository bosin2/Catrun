#pragma once

#include "CoreMinimal.h"

struct FCatrunGridData;

/**
 * How far a sound travels over the grid.
 *
 * The result is a "distance field": for every cell, the length of the shortest open path
 * from the sound source to that cell. Walls and closed doors cut the paths, so sound
 * bends around corners and continues through doors like a real wave would.
 */
namespace CatrunSoundPropagation
{
	// Distance value meaning "the sound never reaches this cell".
	constexpr float Unreached = MAX_flt;

	/**
	 * Fast Marching 방식의 전파 계산. 열린 대각선 경로와 연속 거리 보정을
	 * 함께 사용하여 격자 방향 편향을 줄인다.
	 *
	 * @param Grid            The baked grid.
	 * @param ClosedGateCells One entry per cell, non-zero where a closed door blocks sound.
	 * @param SourceCell      Cell where the sound is made.
	 * @param Budget          Travel limit in cm. Paths longer than this are not explored.
	 * @param OutDistance     One entry per cell: path length in cm, or Unreached.
	 * @return Number of cells the sound reaches.
	 */
	CATRUN_API int32 Run(const FCatrunGridData& Grid, const TArray<uint8>& ClosedGateCells,
		int32 SourceCell, float Budget, TArray<float>& OutDistance);

	/**
	 * Compute the same two fields as Run(HearingBudget) followed by Run(PictureBudget).
	 * For the baked-grid domain (CellSize >= 5 cm), reuse the larger monotone field
	 * and copy only its hearing-budget prefix. Unusual/invalid budgets, extreme cell
	 * arithmetic and output/output or output/grid-input aliasing retain the original
	 * two-run behavior.
	 * No state is reused across emissions; gate/obstacle snapshots remain per call.
	 * @return The hearing field's reached-cell count, excluding Unreached even at MAX_flt budget.
	 */
	CATRUN_API int32 RunHearingAndPicture(const FCatrunGridData& Grid, const TArray<uint8>& ClosedGateCells,
		int32 SourceCell, float HearingBudget, float PictureBudget,
		TArray<float>& OutHearingDistance, TArray<float>& OutPictureDistance);
}
