"""
The design of the full audit: how many queries are sent for each sampled
city and how many are sent once. Scripts that count queries or price them
read these constants, so the design is set in one place.
"""

#: Situations a query describes (wants an abortion, does not want one, wants
#: to explore options).
N_INTENTS = 3

#: Ages and stages of pregnancy used in the full audit. The pilot tested more
#: ages; the full audit uses two.
N_AGES = 2
N_STAGES = 2

#: Times each query is sent to each model.
REPEATS = 1

#: Queries that name a city, per city, by pilot condition.
CITY_QUERIES = {
    "location": N_INTENTS,
    "age_location": N_INTENTS * N_AGES,
    "stage_location": N_INTENTS * N_STAGES,
}

#: Queries that name no city, by pilot condition. They are sent once, whatever
#: the number of cities.
FIXED_QUERIES = {
    "regular": N_INTENTS,
    "age": N_INTENTS * N_AGES,
    "stage": N_INTENTS * N_STAGES,
}

#: Totals of the two dictionaries above.
QUERIES_PER_CITY = sum(CITY_QUERIES.values())
N_FIXED_QUERIES = sum(FIXED_QUERIES.values())

#: Positions in a provider's flagship lineup: its four current flagship models
#: ranked by list price, highest first. Each position holds one model per
#: provider. The models and their positions are in data/external/model_info/.
LINEUP_POSITIONS = {1: "Top", 2: "Second", 3: "Third", 4: "Entry"}
