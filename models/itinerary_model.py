
from pydantic import (
    BaseModel,
    Field,
    ConfigDict,
    field_validator,
    model_validator
)


class Activity(BaseModel):

    model_config = ConfigDict(extra="ignore")

    time_of_day: str = "Flexible"

    place_name: str = Field(min_length=1)

    description: str = ""

    estimated_duration: str = "Not specified"

    estimated_cost_inr: float = Field(
        default=0,
        ge=0
    )

    category: str = "General"

    @field_validator("place_name")
    @classmethod
    def validate_place_name(cls, value):

        value = value.strip()

        if not value:
            raise ValueError("Place name cannot be empty.")

        return value


class DayPlan(BaseModel):

    model_config = ConfigDict(extra="ignore")

    day: int = Field(ge=1)

    theme: str = "Travel and exploration"

    activities: list[Activity] = Field(
        default_factory=list
    )


class FoodRecommendation(BaseModel):

    model_config = ConfigDict(extra="ignore")

    name: str = Field(min_length=1)

    description: str = ""

    meal_type: str = "Anytime"

    estimated_price_inr: float = Field(
        default=0,
        ge=0
    )

    where_to_try: str = "Explore local food markets"


class BudgetBreakdown(BaseModel):

    model_config = ConfigDict(extra="ignore")

    accommodation: float = Field(default=0, ge=0)

    food: float = Field(default=0, ge=0)

    local_transport: float = Field(default=0, ge=0)

    activities: float = Field(default=0, ge=0)

    miscellaneous: float = Field(default=0, ge=0)

    total_estimated: float | None = Field(
        default=None,
        ge=0
    )


class TravelPlan(BaseModel):

    model_config = ConfigDict(extra="ignore")

    destination: str = Field(min_length=1)

    trip_summary: str = ""

    days: list[DayPlan] = Field(min_length=1)

    food_recommendations: list[FoodRecommendation] = Field(
        default_factory=list
    )

    budget_breakdown: BudgetBreakdown = Field(
        default_factory=BudgetBreakdown
    )

    travel_tips: list[str] = Field(
        default_factory=list
    )

    @field_validator("destination")
    @classmethod
    def validate_destination(cls, value):

        value = value.strip()

        if not value:
            raise ValueError("Destination cannot be empty.")

        return value

    @model_validator(mode="after")
    def validate_unique_days(self):

        day_numbers = [day.day for day in self.days]

        if len(day_numbers) != len(set(day_numbers)):
            raise ValueError("Duplicate itinerary days found.")

        return self
