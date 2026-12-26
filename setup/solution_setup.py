"""Create the demo's Power Platform solution: the solution itself, its connections and its settings.

Safe to run again: only missing things are created. The settings' values (site address, e-mail addresses)
are written to the environment only, outside the solution, so an export never contains them.

Usage: python setup/solution_setup.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.dataverse import SOLUTION, Dataverse  # noqa: E402

PUBLISHER = "Zhisong"
CONNECTIONS = {  # name in the solution -> label, connector, key in the private .env
    "zhisong_cesharepoint": ("Customer enquiries - SharePoint", "shared_sharepointonline", "CONN_SHAREPOINT"),
    "zhisong_ceteams": ("Customer enquiries - Teams", "shared_teams", "CONN_TEAMS"),
    "zhisong_ceoutlook": ("Customer enquiries - Outlook", "shared_office365", "CONN_OFFICE365"),
    "zhisong_ceconversion": ("Customer enquiries - Content Conversion", "shared_conversionservice", "CONN_CONVERSION"),
    "zhisong_cedataverse": ("Customer enquiries - Dataverse", "shared_commondataserviceforapps", "CONN_DATAVERSE"),
}
SETTINGS = {  # name in the solution -> label, description, key in the private .env
    "zhisong_CESiteUrl": ("Customer enquiries - site address", "The SharePoint site with the lists.", "SITE_URL"),
    "zhisong_CEMailbox": ("Customer enquiries - mailbox", "The shared mailbox that receives the enquiries.", "MAILBOX"),
    "zhisong_CETeamId": ("Customer enquiries - team ID", "The team that gets the reminder and the alerts.", "TEAM_ID"),
    "zhisong_CEChannelId": ("Customer enquiries - channel ID", "The channel for the reminder and the alerts.", "CHANNEL_ID"),
}
TEXT = 100000000  # environment variable type: text


def main() -> None:
    dv = Dataverse()
    if not dv.find("solutions", "uniquename", f"uniquename eq '{SOLUTION}'"):
        publisher = dv.find("publishers", "publisherid", f"uniquename eq '{PUBLISHER}'")
        if not publisher:
            raise SystemExit(f"Create a publisher with the name {PUBLISHER} and the prefix zhisong first (Power Apps > Solutions > New solution > New publisher).")
        publisher = publisher[0]["publisherid"]
        dv.call("POST", "solutions", {"uniquename": SOLUTION, "friendlyname": "Customer Enquiry Tracker", "version": "1.0.0.0",
                                      "description": "Portfolio demo: customer enquiries from Outlook to Microsoft Lists, synthetic data.", "publisherid@odata.bind": f"/publishers({publisher})"})
        print("created  solution")
    for name, (label, connector, key) in CONNECTIONS.items():
        rows = dv.find("connectionreferences", "connectionid", f"connectionreferencelogicalname eq '{name}'")
        if not rows:
            dv.call("POST", "connectionreferences", {"connectionreferencelogicalname": name, "connectionreferencedisplayname": label,
                                                     "connectorid": f"/providers/Microsoft.PowerApps/apis/{connector}", "connectionid": dv.settings[key]}, solution=True)
            print(f"created  {label}")
        elif rows[0]["connectionid"] != dv.settings[key]:
            dv.call("PATCH", f"connectionreferences({rows[0]['connectionreferenceid']})", {"connectionid": dv.settings[key]})
            print(f"updated  {label}")
    for name, (label, description, key) in SETTINGS.items():
        if not dv.find("environmentvariabledefinitions", "schemaname", f"schemaname eq '{name}'"):
            dv.call("POST", "environmentvariabledefinitions", {"schemaname": name, "displayname": label, "description": description, "type": TEXT}, solution=True)
            print(f"created  {label}")
        definition = dv.find("environmentvariabledefinitions", "environmentvariabledefinitionid", f"schemaname eq '{name}'")[0]["environmentvariabledefinitionid"]
        values = dv.find("environmentvariablevalues", "value", f"_environmentvariabledefinitionid_value eq {definition}")
        if not values:
            dv.call("POST", "environmentvariablevalues", {"value": dv.settings[key], "EnvironmentVariableDefinitionId@odata.bind": f"/environmentvariabledefinitions({definition})"})
            print(f"set      {label}")
        elif values[0]["value"] != dv.settings[key]:
            dv.call("PATCH", f"environmentvariablevalues({values[0]['environmentvariablevalueid']})", {"value": dv.settings[key]})
            print(f"updated  {label}")
    solution = dv.find("solutions", "solutionid", f"uniquename eq '{SOLUTION}'")[0]["solutionid"]
    parts = dv.find("solutioncomponents", "componenttype", f"_solutionid_value eq {solution}")
    print(f"solution {SOLUTION}: {len(parts)} parts")


if __name__ == "__main__":
    main()
