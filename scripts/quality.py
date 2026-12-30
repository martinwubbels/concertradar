"""Conservative title filter shared by discovery and admission."""
import re

COVER = re.compile(
    r"\b(?:tribute(?:s|bands?|shows?|acts?|festivals?)?|covers?|coverbands?|coveracts?|"
    r"the dirty daddies|edwin evers band|come together vii|elvismatters|the simon (?:&|and) garfunkel story|"
    r"covergroep|ode aan|eerbetoon aan|homm?age (?:aan|to)|the music of|"
    r"plays (?:the music of )?[A-Z][\w'-]+|sings [A-Z][\w'-]+|speelt de muziek van)\b",
    re.I,
)
