from fastapi import FastAPI, UploadFile, File
from fastapi.responses import JSONResponse
import pandas as pd
import pulp

app = FastAPI()

@app.post("/optimize")
async def optimize_feed(ingredients: UploadFile = File(...), requirements: UploadFile = File(...)):
    try:
        ingredients_df = pd.read_excel(ingredients.file, sheet_name="Ingredients")
        requirements_df = pd.read_excel(requirements.file, sheet_name="Requirements")

        ingredients = ingredients_df["Ingredient"].tolist()
        costs = dict(zip(ingredients, ingredients_df["Cost"]))

        model = pulp.LpProblem("LeastCostFeedFormulation", pulp.LpMinimize)
        x = {i: pulp.LpVariable(i, lowBound=0) for i in ingredients}
        model += pulp.lpSum([costs[i] * x[i] for i in ingredients])
        model += pulp.lpSum([x[i] for i in ingredients]) == 1

        nutrient_columns = [c for c in ingredients_df.columns if c not in ["Ingredient", "Cost"]]
        for _, row in requirements_df.iterrows():
            nutrient, req_type, value = row["Nutrient"], row["Type"].lower(), row["Value"]
            nutrient_dict = dict(zip(ingredients, ingredients_df[nutrient]))
            if req_type == "min":
                model += pulp.lpSum([nutrient_dict[i] * x[i] for i in ingredients]) >= value
            elif req_type == "max":
                model += pulp.lpSum([nutrient_dict[i] * x[i] for i in ingredients]) <= value

        model.solve()

        mix = {i: round(x[i].varValue, 4) for i in ingredients}
        nutrients = {
            nutrient: round(sum(ingredients_df.loc[ingredients_df["Ingredient"] == i, nutrient].values[0] * x[i].varValue for i in ingredients), 4)
            for nutrient in nutrient_columns
        }

        return JSONResponse({
            "status": pulp.LpStatus[model.status],
            "mix": mix,
            "cost": round(pulp.value(model.objective), 2),
            "nutrients": nutrients
        })

    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})