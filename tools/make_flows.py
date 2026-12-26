"""Writes the flow definitions in flows/. Change this file, run it, then deploy with tools/deploy_flow.py.

  python tools/make_flows.py

A test checks that flows/ is what this file produces.
"""
from __future__ import annotations

import json
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "flows"
API = "/providers/Microsoft.PowerApps/apis/"
OUTLOOK, SHAREPOINT, TEAMS, CONVERSION, DATAVERSE = "shared_office365", "shared_sharepointonline", "shared_teams", "shared_conversionservice", "shared_commondataserviceforapps"
REFERENCES = {OUTLOOK: "zhisong_ceoutlook", SHAREPOINT: "zhisong_cesharepoint", TEAMS: "zhisong_ceteams", CONVERSION: "zhisong_ceconversion", DATAVERSE: "zhisong_cedataverse"}
SETTINGS = {  # name in the flow -> name in the solution, description
    "Customer enquiries - site address (zhisong_CESiteUrl)": ("zhisong_CESiteUrl", "The SharePoint site with the lists."),
    "Customer enquiries - mailbox (zhisong_CEMailbox)": ("zhisong_CEMailbox", "The shared mailbox that receives the enquiries."),
    "Customer enquiries - team ID (zhisong_CETeamId)": ("zhisong_CETeamId", "The team that gets the reminder and the alerts."),
    "Customer enquiries - channel ID (zhisong_CEChannelId)": ("zhisong_CEChannelId", "The channel for the reminder and the alerts."),
}
SITE, BOX, TEAM, CHANNEL = (f"parameters('{name}')" for name in SETTINGS)
OK, FAILED, ANY = ["Succeeded"], ["Failed", "TimedOut"], ["Succeeded", "Failed", "TimedOut", "Skipped"]
RUN_LINK = "'https://make.powerautomate.com/environments/', workflow()?['tags']?['environmentName'], '/flows/', workflow()?['name'], '/runs/', workflow()?['run']?['name']"


# ---------------------------------------------------------------- building blocks
def connector(api: str, operation: str, parameters: dict, **more) -> dict:
    return {"type": "OpenApiConnection", "inputs": {"host": {"apiId": API + api, "connectionName": api, "operationId": operation}, "parameters": parameters, "authentication": "@parameters('$authentication')"}, **more}


def compose(value) -> dict:
    return {"type": "Compose", "inputs": value}


def query(source: str, where: str) -> dict:
    return {"type": "Query", "inputs": {"from": "@" + source, "where": "@" + where}}


def select(source: str, value) -> dict:
    return {"type": "Select", "inputs": {"from": "@" + source, "select": value}}


def condition(test: str, yes: dict, no: dict | None = None, **more) -> dict:
    return {"type": "If", "expression": {"and": [{"equals": ["@" + test, True]}]}, "actions": yes, "else": {"actions": no or {}}, **more}


def chain(steps: dict) -> dict:
    """Each step runs after the one before it, unless it says otherwise."""
    done, before = {}, None
    for name, step in steps.items():
        done[name] = {"runAfter": {before: OK} if before else {}, **step}
        before = name
    return done


def rest(method: str, uri: str, body: str = "", etag: str = "") -> dict:
    """A SharePoint request. PATCH changes only the given columns, and only if nobody changed the item since `etag`."""
    headers = {"Accept": "application/json;odata=minimalmetadata", "Content-Type": "application/json;odata=nometadata"}
    if method == "PATCH":
        headers |= {"X-HTTP-Method": "MERGE", "IF-MATCH": etag or "*"}
    parameters = {"dataset": "@" + SITE, "parameters/method": "GET" if method == "GET" else "POST", "parameters/uri": uri, "parameters/headers": headers}
    if body:
        parameters["parameters/body"] = body
    step = connector(SHAREPOINT, "HttpRequest", parameters)
    step["inputs"]["retryPolicy"] = {"type": "fixed", "count": 2, "interval": "PT5S"}
    return step


def items(name: str) -> str:
    return f"_api/web/lists/getbytitle('{name}')/items"


def escaped(text: str) -> str:
    return f"replace(replace({text}, '&', '&amp;'), '<', '&lt;')"


def alert(title: str, subject: str, link: str, link_text: str) -> dict:
    return connector(TEAMS, "PostMessageToConversation", {
        "poster": "Flow bot", "location": "Channel", "body/recipient/groupId": "@" + TEAM, "body/recipient/channelId": "@" + CHANNEL,
        "body/messageBody": f"@concat('<p><b>{title}</b><br>', {escaped(subject)}, '<br><a href=\"', {link}, '\">{link_text}</a></p>')"})


def stop(code: str, message: str) -> dict:
    return {"type": "Terminate", "runAfter": {"Tell_the_team": ANY}, "inputs": {"runStatus": "Failed", "runError": {"code": code, "message": message}}}


def flow(name: str, description: str, trigger: dict, actions: dict) -> dict:
    text = json.dumps([trigger, actions])
    return {"name": name, "description": description, "flow": {"schemaVersion": "1.0.0.0", "properties": {
        "connectionReferences": {api: {"runtimeSource": "embedded", "connection": {"connectionReferenceLogicalName": reference}, "api": {"name": api}}
                                 for api, reference in REFERENCES.items() if f'"{api}"' in text},
        "definition": {"$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#", "contentVersion": "1.0.0.0",
                       "parameters": {"$authentication": {"defaultValue": {}, "type": "SecureObject"}, "$connections": {"defaultValue": {}, "type": "Object"},
                                      **{key: {"type": "String", "metadata": {"schemaName": schema, "description": about}} for key, (schema, about) in SETTINGS.items() if key in text}},
                       "triggers": trigger, "actions": actions}}}}


# ---------------------------------------------------------------- 1 and 2: add each email to the log
def subject_of(mail) -> str:
    return f"if(empty(trim(coalesce({mail('subject')}, ''))), '(no subject)', take({mail('subject')}, 255))"


def log_row(mail, direction: str, text_step: str) -> dict:
    """The two steps that add one email to the log. `mail` gives the expression for a field of the email."""
    return {
        text_step: connector(CONVERSION, "HtmlToText", {"Content": f"@concat('<div>', coalesce({mail('body')}, ''), '</div>')"}),
        "Add_to_the_log" if text_step == "Email_as_text" else f"Add_{direction}": connector(SHAREPOINT, "PostItem", {
            "dataset": "@" + SITE, "table": "Email log",
            "item/Title": "@" + subject_of(mail),
            "item/CEMessageId": f"@take({mail('internetMessageId')}, 255)",
            "item/CEDirection/Value": direction,
            "item/CEFrom": f"@take(coalesce({mail('from')}, ''), 255)",
            "item/CETo": f"@concat(coalesce({mail('toRecipients')}, ''), if(empty({mail('ccRecipients')}), '', concat('; ', {mail('ccRecipients')})))",
            "item/CEReceived": "@" + mail("receivedDateTime"),
            "item/CEAttachment": f"@coalesce({mail('hasAttachments')}, false)",
            "item/CEText": f"@take(trim(string(outputs('{text_step}')?['body'])), 20000)",
            "item/CEConversation": f"@take(coalesce({mail('conversationId')}, ''), 255)",
            "item/CEStatus/Value": "New", "item/CEAttempts": 0}),
    }


def capture(name: str, description: str, folder: str, direction: str) -> dict:
    def mail(field: str) -> str:
        return f"triggerOutputs()?['body/{field}']"
    subject = subject_of(mail)
    trigger = connector(OUTLOOK, "SharedMailboxOnNewEmailV2", {"mailboxAddress": "@" + BOX, "folderId": folder, "includeAttachments": False, "hasAttachments": False},
                        recurrence={"frequency": "Minute", "interval": 1}, splitOn="@triggerOutputs()?['body/value']")
    log = log_row(mail, direction, "Email_as_text")
    return flow(name, description, {"When_an_email_arrives": trigger}, {
        "Log_the_email": {"type": "Scope", "runAfter": {}, "actions": chain(log)},
        "Already_in_the_log": {
            "type": "If", "runAfter": {"Log_the_email": FAILED},
            "description": "The list refuses a second row with the same message ID. That is not a problem: the email is logged once.",
            "expression": {"and": [{"contains": ["@string(outputs('Add_to_the_log'))", "duplicate values were found"]}]},
            "actions": {},
            "else": {"actions": chain({
                "Tell_the_team": alert("An email could not be logged.", f"concat('Subject: ', {subject})", f"concat({RUN_LINK})", "Open the flow run"),
                "Stop_as_failed": stop("EmailNotLogged", "The email could not be added to the log.")})}}})


# ---------------------------------------------------------------- 3: work through the log
DETAILS = {  # column -> field in the AI's answer, name in "Missing details" (empty: never listed as missing)
    "CEEventType": ("eventType", "event type"), "CEEventDate": ("eventDate", "date"), "CEGuests": ("guests", "guests"),
    "CELocation": ("location", "location"), "CEBudget": ("budget", "budget"), "CEPhone": ("phone", ""), "CERequests": ("specialRequests", ""),
}
FIELDS = ("customer", "phone", "eventType", "eventDate", "guests", "location", "specialRequests", "budget", "customerEmail")
TYPES = ("enquiry", "details", "proposal", "confirmation", "decline", "other")
UPDATES = ("fill", "propose", "confirm", "close", "touch")
APPLY, CREATE, IGNORE = "Apply to the chosen enquiry", "Create new enquiry", "Ignore"  # the choices in the Decision column
ANSWER_SCHEMA = {
    "type": "object", "required": ["emailType", "clear", "evidence", "asksForChanges", "language", "fields"],
    "properties": {"emailType": {"type": "string", "enum": list(TYPES)}, "clear": {"type": "boolean"}, "evidence": {"type": "string"},
                   "asksForChanges": {"type": "boolean"}, "language": {"type": "string"},
                   "fields": {"type": "object", "required": list(FIELDS), "properties": {
                       name: {"type": "object", "required": ["value", "state"], "properties": {"value": {"type": "string"}, "state": {"type": "string"}}} for name in FIELDS}}}}
LOG_COLUMNS = "Id,Title,CEMessageId,CEDirection,CEFrom,CETo,CEReceived,CEText,CEConversation,CEStatus,CEAttempts,CEType,CEAnswer,CEEnquiryId,CEDecision"
ENQUIRY_COLUMNS = "Id,Title,CEEmail,CEStage,CELastEmail,CEProposalSent,CECheck,CEReason,CESource,CEApplied," + ",".join(DETAILS)


def out(step: str, *path: str) -> str:
    return f"outputs('{step}')" + "".join(f"?['{p}']" for p in path)


def quoted(text: str) -> str:
    """For use between single quotes in a SharePoint filter."""
    return f"@{{encodeUriComponent(replace({text}, '''', ''''''))}}"


def as_json(text: str) -> str:
    """The text as a JSON string, with quotes and line ends escaped."""
    return f"substring(string(createArray({text})), 1, sub(length(string(createArray({text}))), 2))"


def pair(column: str, json_text: str) -> str:
    return f"concat('\"{column}\":', {json_text})"


def process() -> dict:
    row = lambda column: out("Row", column)  # noqa: E731
    said = lambda *path: "body('Answer')" + "".join(f"?['{p}']" for p in path)  # noqa: E731
    old = lambda column: out("Old", column)  # noqa: E731
    action = out("Decide", "action")
    incoming = f"equals({row('CEDirection')}, 'In')"
    is_new = f"equals({action}, 'create')"
    later = f"or(empty({old('CELastEmail')}), greater(ticks({row('CEReceived')}), ticks(coalesce({old('CELastEmail')}, '1900-01-01T00:00:00Z'))))"
    applied_before = "not(empty(body('Already_applied')))"

    decided = f"not(empty({row('CEDecision')}))"
    chose = lambda decision: f"equals({row('CEDecision')}, '{decision}')"  # noqa: E731
    saved_answer = f"and({decided}, not(empty({row('CEAnswer')})))"
    from_staff = f"and({incoming}, contains({out('Staff')}, toLower({row('CEFrom')})))"
    by_person = f"and({chose(APPLY)}, contains(createArray('fill', 'propose', 'confirm', 'touch'), {action}))"
    waits = f"contains(createArray('person', 'ask'), {action})"

    def found(field: str) -> str:
        return f"if(equals({said('fields', field, 'state')}, 'found'), trim(coalesce({said('fields', field, 'value')}, '')), '')"

    def new_value(column: str, field: str) -> str:
        if column == "CEEventType":
            return f"if(contains({out('Event_types')}, {found(field)}), {found(field)}, '')"
        if column == "CEGuests":
            return f"if(isInt({found(field)}), string(int({found(field)})), '')"
        return f"take({found(field)}, {10 if column == 'CEEventDate' else 2000 if column == 'CERequests' else 255})"

    def old_value(column: str) -> str:
        if column == "CEEventDate":  # stored as midnight in the site's time zone; half a day later is the right date everywhere
            return f"if(empty({old(column)}), '', formatDateTime(addHours({old(column)}, 12), 'yyyy-MM-dd'))"
        if column == "CEGuests":
            return f"if(equals({old(column)}, null), '', formatNumber({old(column)}, '0', 'en-US'))"
        return f"coalesce({old(column)}, '')"

    customer_email = f"toLower({found('customerEmail')})"

    def save_value(column: str, field: str) -> str:
        new = new_value(column, field)
        if column != "CERequests":
            return new
        was = old_value(column)  # requests are added to the old ones: an allergy must never disappear
        return f"if(or(empty({was}), empty({new})), {new}, if(contains(toLower({was}), toLower({new})), {was}, take(concat({was}, '; ', {new}), 2000)))"

    kind = (f"if({from_staff}, 'staff', if(not({said('clear')}), 'unclear', "
            f"if(not({incoming}), if(equals({said('emailType')}, 'proposal'), 'us_proposal', 'us_other'), if(equals({said('emailType')}, 'proposal'), 'unclear', "
            f"if(and(equals({said('emailType')}, 'confirmation'), {said('asksForChanges')}), 'confirmation_changes', {said('emailType')})))))")
    other_customer = f"and(equals({out('Matched_by')}, 'Reference'), not(equals({out('Kind')}, 'staff')), not(equals(toLower(coalesce({out('Enquiry', 'CEEmail')}, '')), {out('Address')})))"
    has_details = "or(" + ", ".join(f"not(empty({new_value(column, field)}))" for column, (field, _) in DETAILS.items() if column != "CEPhone") + ")"  # a phone number is often just the signature
    rule = f"{out('Rules', 'automatic')}?[concat({out('Kind_for_the_rule')}, '|', {out('Match')}, if(equals({out('Match')}, 'one'), concat('|', {out('Enquiry', 'CEStage')}), ''))]"
    waiting = f"or({waits}, not(empty(body('Others_waiting')?['value'])))"
    waiting_reason = f"if({waits}, {out('Decide', 'reason')}, if(empty(body('Others_waiting')?['value']), '', coalesce(first(body('Others_waiting')?['value'])?['CENote'], '')))"
    marked = f"and(contains(createArray('one', 'several'), {out('Match')}), not({is_new}))"

    # a yes can bring details with it: they are saved like any other detail, and a different value waits for a person
    takes_details = f"and({out('Takes_details')}, not(equals({action}, 'person')))"
    differs = f"and(not({decided}), {out('Takes_details')}, not(empty(body('Different_details'))))"
    closed_but_open = f"and(equals({out('Match')}, 'closed'), contains(createArray('Thread', 'Reference'), {out('Matched_by')}), not(empty(body('Open_by_address'))), not(equals({out('Kind')}, 'us_other')))"

    confirms = f"and(equals({action}, 'confirm'), not(equals({old('CEStage')}, 'Confirmed')))"  # the first confirmation date stays
    missing = f"join(union(body('Missing_names'), if(empty(if({is_new}, {out('Address')}, {old('CEEmail')})), createArray('customer email'), json('[]'))), ', ')"

    columns = [  # one JSON "column":value per entry; empty entries are dropped
        f"if({is_new}, {pair('CEStage', as_json(chr(39) + 'New' + chr(39)))}, '')",
        f"if({is_new}, {pair('CECustomer', as_json(f'''if(empty({found('customer')}), if(empty({out('Address')}), '(unknown customer)', {out('Address')}), take({found('customer')}, 255))'''))}, '')",
        f"if({is_new}, {pair('CEEmail', as_json(out('Address')))}, '')",
        f"if({is_new}, {pair('CELanguage', as_json(f'''if(contains(createArray('English', 'Spanish'), {said('language')}), {said('language')}, 'Other')'''))}, '')",
        f"if({is_new}, {pair('CEReceived', as_json(row('CEReceived')))}, '')",
        f"if({is_new}, {pair('CESource', as_json(row('CEMessageId')))}, '')",
        f"if(or({is_new}, {takes_details}, {by_person}), {pair('CEMissing', as_json(missing))}, '')",
        f"if(and(equals({action}, 'propose'), equals({old('CEStage')}, 'New')), {pair('CEStage', as_json(chr(39) + 'Proposal sent' + chr(39)))}, '')",
        f"if(and(equals({action}, 'propose'), or(empty({old('CEProposalSent')}), greater(ticks({row('CEReceived')}), ticks(coalesce({old('CEProposalSent')}, '1900-01-01T00:00:00Z'))))), {pair('CEProposalSent', as_json(row('CEReceived')))}, '')",
        f"if({confirms}, {pair('CEStage', as_json(chr(39) + 'Confirmed' + chr(39)))}, '')",
        f"if({confirms}, {pair('CEConfirmed', as_json(row('CEReceived')))}, '')",
        f"if(equals({action}, 'close'), {pair('CEStage', as_json(chr(39) + 'Closed' + chr(39)))}, '')",
        f"if(and({out('Changes_the_enquiry')}, {later}), {pair('CELastEmail', as_json(row('CEReceived')))}, '')",
        f"if(and({out('Changes_the_enquiry')}, {later}), {pair('CELastFrom', as_json(f'''if({incoming}, 'Customer', 'Us')'''))}, '')",
        f"if({out('Changes_the_enquiry')}, {pair('CEApplied', as_json(f'''concat(coalesce({old('CEApplied')}, ''), {row('CEMessageId')}, decodeUriComponent('%0A'))'''))}, '')",
        f"if(and({applied_before}, empty({old('Title')})), {pair('Title', as_json(f'''concat('ENQ-', formatNumber({old('Id')}, '0000', 'en-US'))'''))}, '')",
        f"if(and({marked}, or(not(equals(coalesce({old('CECheck')}, false), {waiting})), not(equals(coalesce({old('CEReason')}, ''), {waiting_reason})))), {pair('CECheck', f'''if({waiting}, 'true', 'false')''')}, '')",
        f"if(and({marked}, or(not(equals(coalesce({old('CECheck')}, false), {waiting})), not(equals(coalesce({old('CEReason')}, ''), {waiting_reason})))), {pair('CEReason', as_json(waiting_reason))}, '')",
    ]

    def save_row(**values) -> dict:
        return rest("PATCH", f"{items('Email log')}(@{{{row('Id')}}})", "@string(outputs('Row_result'))" if not values else json.dumps(values, ensure_ascii=False))

    read = {
        "Answer_is_saved_already": {**condition(saved_answer, {}, {"Read_email": {"runAfter": {}, **connector(DATAVERSE, "aibuilderpredict_customprompt", {
            "recordId": "{{prompt:CE Read email}}", "item/requestv2/direction": "@" + row("CEDirection"), "item/requestv2/subject": "@coalesce(" + row("Title") + ", '')",
            "item/requestv2/text": "@coalesce(" + row("CEText") + ", '')", "item/requestv2/received": f"@formatDateTime({row('CEReceived')}, 'yyyy-MM-dd')",
            "item/requestv2/eventTypes": f"@join({out('Event_types')}, ', ')"}, limit={"timeout": "PT2M"})}}),
                                    "description": "After a decision by a person, the saved answer is used. The AI doesn't read the email again."},
        "Answer": {"type": "ParseJson", "description": "An answer in another form fails here and counts as a failed attempt.",
                   "inputs": {"content": f"@if({saved_answer}, {row('CEAnswer')}, {out('Read_email', 'body', 'responsev2', 'predictionOutput', 'text')})", "schema": ANSWER_SCHEMA}},
        "Recipients": query(f"split(replace(toLower(coalesce({row('CETo')}, '')), ' ', ''), ';')", f"and(not(empty(item())), not(contains({out('Staff')}, item())))"),
        "Address": compose(f"@if({from_staff}, if(and(contains({customer_email}, '@'), not(contains({out('Staff')}, {customer_email}))), take({customer_email}, 255), ''), if({incoming}, toLower({row('CEFrom')}), coalesce(first(body('Recipients')), '')))"),
        "Kind": compose("@" + kind),
        "Newest_words": compose(f"@toUpper(concat({row('Title')}, ' ', first(split(first(split(coalesce({row('CEText')}, ''), concat(decodeUriComponent('%0A'), 'From: '))), '-----'))))"),
        "After_ENQ": compose(f"@split(concat({out('Newest_words')}, 'ENQ-'), 'ENQ-')[1]"),
        "Numbers": query(f"createArray(take({out('After_ENQ')}, 4), take({out('After_ENQ')}, 5), take({out('After_ENQ')}, 6))", "and(greaterOrEquals(length(trim(item())), 4), isInt(trim(item())))"),
        "Reference": compose("@if(empty(body('Numbers')), '(none)', concat('ENQ-', trim(last(body('Numbers')))))"),
        "Same_conversation": rest("GET", f"{items('Email log')}?$select=CEEnquiryId&$top=100&$filter=CEConversation eq '{quoted('if(empty(' + row('CEConversation') + '), ' + chr(39) + '(none)' + chr(39) + ', ' + row('CEConversation') + ')')}' and CEStatus eq 'Done' and CEEnquiryId ne null and Id ne @{{{row('Id')}}}"),
        "Conversation_IDs": select("body('Same_conversation')?['value']", "@item()?['CEEnquiryId']"),
        "ID_filter": select("union(body('Conversation_IDs'), body('Conversation_IDs'))", "@concat(' or Id eq ', string(item()))"),
        "Possible_enquiries": rest("GET", f"{items('Enquiries')}?$select={ENQUIRY_COLUMNS}&$orderby=Id desc&$top=200&$filter=CESource eq '{quoted(row('CEMessageId'))}' or Title eq '@{{{out('Reference')}}}' or CEEmail eq '{quoted('if(empty(' + out('Address') + '), ' + chr(39) + '(none)' + chr(39) + ', ' + out('Address') + ')')}'@{{join(body('ID_filter'), '')}} or Id eq @{{coalesce({row('CEEnquiryId')}, 0)}}"),
        "Already_applied": query("body('Possible_enquiries')?['value']", f"or(equals(item()?['CESource'], {row('CEMessageId')}), contains(coalesce(item()?['CEApplied'], ''), {row('CEMessageId')}))"),
        "By_thread": query("body('Possible_enquiries')?['value']", "contains(body('Conversation_IDs'), item()?['Id'])"),
        "By_reference": query("body('Possible_enquiries')?['value']", f"equals(item()?['Title'], {out('Reference')})"),
        "By_address": query("body('Possible_enquiries')?['value']", f"and(not(empty({out('Address')})), equals(toLower(coalesce(item()?['CEEmail'], '')), {out('Address')}))"),
        "Chosen": query("body('Possible_enquiries')?['value']", f"equals(item()?['Id'], {row('CEEnquiryId')})"),
        "Matched_by": compose(f"@if(or({chose(APPLY)}, {chose(IGNORE)}), 'Person', if(not(empty(body('By_thread'))), 'Thread', if(not(empty(body('By_reference'))), 'Reference', if(not(empty(body('By_address'))), 'Address', ''))))"),
        "Found": compose(f"@if(equals({out('Matched_by')}, 'Person'), body('Chosen'), if(equals({out('Matched_by')}, 'Thread'), body('By_thread'), if(equals({out('Matched_by')}, 'Reference'), body('By_reference'), body('By_address'))))"),
        "Open": query(out("Found"), "not(equals(item()?['CEStage'], 'Closed'))"),
        "Match": compose(f"@if(or(equals(length(body('Open')), 1), and(equals({out('Matched_by')}, 'Person'), not(empty({out('Found')})))), 'one', if(greater(length(body('Open')), 1), 'several', if(empty({out('Found')}), 'none', 'closed')))"),
        "Enquiry": compose(f"@if({applied_before}, first(body('Already_applied')), if(not(empty(body('Open'))), first(body('Open')), if(empty({out('Found')}), json('{{}}'), first({out('Found')}))))"),
        "Open_by_address": query("body('By_address')", "not(equals(item()?['CEStage'], 'Closed'))"),
        "Kind_for_the_rule": {**compose(f"@if(and(equals({out('Kind')}, 'other'), contains(createArray('one', 'none'), {out('Match')}), {has_details}), 'details', {out('Kind')})"),
                              "description": "A short email such as 'our budget is 2,500 euros' looks like 'other' to the AI. If it holds event details, it counts as new details, so nothing gets lost."},
        "Automatic_rule": compose({"action": f"@if(or({other_customer}, {closed_but_open}), 'person', coalesce({rule}?['action'], 'person'))",
                                   "reason": f"@if({other_customer}, 'The reference in this email belongs to an enquiry of another customer.', if({closed_but_open}, 'This conversation belongs to a closed enquiry, but the customer has an open one. Choose the right one.', coalesce({rule}?['reason'], 'There is no rule for this email.')))"}),
        "Rule": compose({
            "action": f"@if({chose(IGNORE)}, 'ignore', if({applied_before}, 'already', if({chose(CREATE)}, 'create', if({chose(APPLY)}, "
                      f"if(or(empty(body('Chosen')), empty({row('CEType')})), 'ask', coalesce({out('Rules', 'person')}?[coalesce({row('CEType')}, 'other')], 'ask')), {out('Automatic_rule', 'action')}))))",
            "reason": f"@if({chose(APPLY)}, if(and(empty(body('Chosen')), not({applied_before})), 'Choose the Enquiry first, then pick the Decision again.', if(and(empty({row('CEType')}), not({applied_before})), "
                      f"'Choose the Email type first, then pick the Decision again.', 'Decided by a person.')), if({decided}, 'Decided by a person.', if({applied_before}, '', {out('Automatic_rule', 'reason')})))"}),
        "Takes_details": compose(f"@or(contains(createArray('fill', 'confirm'), {out('Rule', 'action')}), and(equals({out('Rule', 'action')}, 'touch'), equals({out('Kind')}, 'confirmation')))"),
        "Old": compose(f"@if(equals({out('Rule', 'action')}, 'create'), json('{{}}'), {out('Enquiry')})"),
        "Details": compose([{"column": column, "name": name, "new": "@" + new_value(column, field), "old": "@" + old_value(column), "save": "@" + save_value(column, field)} for column, (field, name) in DETAILS.items()]),
        "New_details": query(out("Details"), "and(not(empty(item()?['new'])), empty(item()?['old']))"),
        "Different_details": query(out("Details"), "and(not(empty(item()?['new'])), not(empty(item()?['old'])), not(equals(toLower(item()?['new']), toLower(item()?['old']))))"),
        "Still_missing": query(out("Details"), "and(not(empty(item()?['name'])), empty(item()?['new']), empty(item()?['old']))"),
        "Missing_names": select("body('Still_missing')", "@item()?['name']"),
        "Decide": compose({"action": f"@if({differs}, 'person', {out('Rule', 'action')})",
                           "reason": f"@if({differs}, 'New details differ from the record.', {out('Rule', 'reason')})"}),
        "Changes_the_enquiry": compose(f"@contains(createArray('create', {', '.join(repr(a) for a in UPDATES)}), {action})"),
        "Others_waiting": rest("GET", f"{items('Email log')}?$select=CENote&$orderby=CEReceived desc&$top=1&$filter=CEStatus eq 'Needs checking' and CEEnquiryId eq @{{coalesce({old('Id')}, 0)}} and Id ne @{{{row('Id')}}}"),
        "Detail_columns": select(f"if({by_person}, union(body('New_details'), body('Different_details')), if(or({is_new}, {takes_details}), body('New_details'), json('[]')))",
                                 f"@concat('\"', item()?['column'], '\":', if(equals(item()?['column'], 'CEGuests'), item()?['save'], {as_json(chr(105) + 'tem()?[' + chr(39) + 'save' + chr(39) + ']')}))"),
        "All_columns": compose(["@" + c for c in columns]),
        "Other_columns": query(out("All_columns"), "not(empty(item()))"),
        "Columns_to_save": compose("@union(body('Detail_columns'), body('Other_columns'))"),
        "New_or_existing": {
            "type": "Switch", "expression": f"@if({is_new}, 'create', if(empty({out('Columns_to_save')}), 'nothing', 'update'))", "default": {"actions": {}},
            "cases": {
                "Create": {"case": "create", "actions": chain({
                    "Owner": rest("POST", "_api/web/ensureuser", f"@concat('{{\"logonName\":\"i:0#.f|membership|', trim({out('Settings', 'Default owner')}), '\"}}')"),
                    "Create_enquiry": rest("POST", items("Enquiries"), f"@concat('{{\"CEOwnerId\":', string(body('Owner')?['Id']), ',', join({out('Columns_to_save')}, ','), '}}')"),
                    "Set_reference": rest("PATCH", f"{items('Enquiries')}(@{{body('Create_enquiry')?['Id']}})", "{\"Title\":\"ENQ-@{formatNumber(body('Create_enquiry')?['Id'], '0000', 'en-US')}\"}")})},
                "Update": {"case": "update", "actions": chain({
                    "Update_enquiry": rest("PATCH", f"{items('Enquiries')}(@{{{old('Id')}}})", f"@concat('{{', join({out('Columns_to_save')}, ','), '}}')", etag=f"@{{{old('odata.etag')}}}")})}}},
        "Row_result": compose({
            "CEStatus": f"@if({waits}, 'Needs checking', if(equals({action}, 'ignore'), 'Ignored', 'Done'))",
            "CEType": f"@if({decided}, {row('CEType')}, {said('emailType')})", "CEDecision": f"@if(equals({action}, 'ask'), null, {row('CEDecision')})", "CEAnswer": f"@string(body('Answer'))",
            "CEMatchedBy": f"@if(or({is_new}, equals({old('CESource')}, {row('CEMessageId')})), 'New enquiry', if(empty({out('Matched_by')}), null, {out('Matched_by')}))",
            "CEEnquiryId": f"@if({is_new}, body('Create_enquiry')?['Id'], {old('Id')})",
            "CENote": f"@{out('Decide', 'reason')}"}),
        "Save_row": save_row(),
        "Waiting_emails": rest("GET", f"{items('Email log')}?$select=CEEnquiryId,CENote&$orderby=CEReceived desc&$top=500&$filter=CEStatus eq 'Needs checking'"),
        "Marked_enquiries": rest("GET", f"{items('Enquiries')}?$select=Id,CEReason&$top=500&$filter=CECheck eq 1"),
        "Every_marked_enquiry": {  # a decision can move an email away from an enquiry: that one loses its mark, or shows the next reason
            "type": "Foreach", "foreach": "@body('Marked_enquiries')?['value']", "actions": chain({
                "Its_waiting_emails": query("body('Waiting_emails')?['value']", "equals(item()?['CEEnquiryId'], items('Every_marked_enquiry')?['Id'])"),
                "Mark_is_out_of_date": condition(
                    "or(empty(body('Its_waiting_emails')), not(equals(coalesce(first(body('Its_waiting_emails'))?['CENote'], ''), coalesce(items('Every_marked_enquiry')?['CEReason'], ''))))",
                    {"Correct_the_mark": {"runAfter": {}, **rest("PATCH", f"{items('Enquiries')}(@{{items('Every_marked_enquiry')?['Id']}})",
                        f"@concat('{{\"CECheck\":', if(empty(body('Its_waiting_emails')), 'false', 'true'), ',\"CEReason\":', {as_json('coalesce(first(body(' + chr(39) + 'Its_waiting_emails' + chr(39) + '))?[' + chr(39) + 'CENote' + chr(39) + '], ' + chr(39) * 2 + ')')}, '}}')")}})})},
    }
    handle = {
        "Mark_as_processing": rest("PATCH", f"{items('Email log')}(@{{{row('Id')}}})", f"{{\"CEStatus\":\"Processing\",\"CEAttempts\":@{{{out('Attempt')}}}}}"),
        "Subject_to_ignore": query(f"split(coalesce({out('Settings', 'Subjects to ignore')}, ''), ';')", f"and(not(empty(trim(item()))), startsWith(toLower({row('Title')}), toLower(trim(item()))))"),
        "Automatic_reply": condition(f"and({incoming}, not({decided}), not(empty(body('Subject_to_ignore'))))",
                                     {"Save_as_ignored": {"runAfter": {}, **save_row(CEStatus="Ignored", CENote="Automatic reply. Not read by the AI.")}}, chain(read)),
    }
    one_row = {
        "Row": compose("@first(body('Next_row')?['value'])"),
        "Attempt": compose(f"@if(equals({row('CEStatus')}, 'Processing'), add(int(coalesce({row('CEAttempts')}, 0)), 1), 1)"),
        "Too_many_attempts": condition(f"greater({out('Attempt')}, 3)", chain({
            "Save_as_failed": save_row(CEStatus="Failed", CENote="Three attempts failed. Set Status back to New to try again."),
            "Tell_the_team_about_the_email": alert("An email could not be processed.", f"concat('Subject: ', {row('Title')})", f"concat({SITE}, '/Lists/EmailLog/DispForm.aspx?ID=', string({row('Id')}))", "Open it in the Email log")}), {
            "Handle_the_email": {"type": "Scope", "runAfter": {}, "actions": chain(handle)},
            "Wait_before_the_next_attempt": {"type": "Wait", "runAfter": {"Handle_the_email": FAILED}, "inputs": {"interval": {"count": 10, "unit": "Second"}}}}),
    }
    waiting_rows = "CEStatus eq 'New' or CEStatus eq 'Processing' or (CEStatus eq 'Needs checking' and CEDecision ne null)"
    actions = chain({
        "Finished": {"type": "InitializeVariable", "inputs": {"variables": [{"name": "Finished", "type": "boolean", "value": False}]}},
        "Rules": compose("{{rules}}"),
        "Settings_list": rest("GET", f"{items('Settings')}?$select=Title,CEValue"),
        "Settings_as_text": select("body('Settings_list')?['value']", f"@concat({as_json(chr(105) + 'tem()?[' + chr(39) + 'Title' + chr(39) + ']')}, ':', {as_json('coalesce(item()?[' + chr(39) + 'CEValue' + chr(39) + '], ' + chr(39) * 2 + ')')})"),
        "Settings": compose("@json(concat('{', join(body('Settings_as_text'), ','), '}'))"),
        "Staff": compose(f"@split(replace(toLower(concat({BOX}, ';', coalesce({out('Settings', 'Staff addresses')}, ''))), ' ', ''), ';')"),
        "Event_type_column": rest("GET", "_api/web/lists/getbytitle('Enquiries')/fields/getbyinternalnameortitle('CEEventType')?$select=Choices"),
        "Event_types": compose("@body('Event_type_column')?['Choices']"),
        "Work_through_the_log": {
            "type": "Until", "expression": "@equals(variables('Finished'), true)", "limit": {"count": 200, "timeout": "PT2H"}, "actions": chain({
                "Next_row": rest("GET", f"{items('Email log')}?$select={LOG_COLUMNS}&$orderby=CEReceived,Id&$top=1&$filter={waiting_rows}"),
                "Nothing_left": condition("empty(body('Next_row')?['value'])",
                                          {"Finish": {"type": "SetVariable", "runAfter": {}, "inputs": {"name": "Finished", "value": True}}}, chain(one_row))})},
    })
    work = {name: actions.pop(name) for name in list(actions) if name != "Finished"}
    work["Rules"]["runAfter"] = {}
    actions["Work"] = {"type": "Scope", "runAfter": {"Finished": OK}, "actions": work}
    actions["When_the_flow_fails"] = {"type": "Scope", "runAfter": {"Work": FAILED}, "actions": chain({
        "Tell_the_team": alert("The Email log could not be processed.", "'The next email starts the flow again.'", f"concat({RUN_LINK})", "Open the flow run"),
        "Stop_as_failed": stop("LogNotProcessed", "The Email log could not be processed.")})}
    status, decision = "triggerBody()?['CEStatus']?['Value']", "triggerBody()?['CEDecision']?['Value']"
    trigger = connector(SHAREPOINT, "GetOnUpdatedItems", {"dataset": "@" + SITE, "table": "Email log"},
                        recurrence={"frequency": "Minute", "interval": 1}, splitOn="@triggerOutputs()?['body/value']",
                        conditions=[{"expression": f"@or(equals({status}, 'New'), and(equals({status}, 'Needs checking'), not(empty({decision}))))"}],
                        runtimeConfiguration={"concurrency": {"runs": 1}})
    return flow("Enquiry - Process email log", "Reads each waiting email with AI, finds its enquiry and applies the rules. One email at a time, oldest first.",
                {"When_a_log_row_is_new_or_decided": trigger}, actions)


# ---------------------------------------------------------------- 4: once a day
def weekdays_until(moment: str) -> str:
    """How many days from Monday to Friday there have been up to and including this date. 1 January 0001 was a Monday."""
    days = f"div(ticks({moment}), 864000000000)"
    return f"add(mul(div({days}, 7), 5), min(add(mod({days}, 7), 1), 5))"


def daily_check() -> dict:
    local = lambda moment: f"convertFromUtc({moment}, '{{{{TIME_ZONE}}}}')"  # noqa: E731
    catch_up = {
        "First_log_row": rest("GET", f"{items('Email log')}?$select=CEReceived&$orderby=CEReceived&$top=1"),
        "Look_back_to": compose("@if(greater(ticks(coalesce(first(body('First_log_row')?['value'])?['CEReceived'], utcNow())), ticks(addDays(utcNow(), -14))), "
                                "coalesce(first(body('First_log_row')?['value'])?['CEReceived'], utcNow()), addDays(utcNow(), -14))"),
        "Logged_emails": rest("GET", f"{items('Email log')}?$select=CEMessageId&$top=5000&$filter=CEReceived ge datetime'@{{formatDateTime(addHours(outputs('Look_back_to'), -1), 'yyyy-MM-ddTHH:mm:ssZ')}}'"),
        "Logged_IDs": select("body('Logged_emails')?['value']", "@item()?['CEMessageId']"),
    }
    for folder, direction in (("Inbox", "In"), ("SentItems", "Out")):
        loop = f"Every_missing_{direction}"
        catch_up |= {
            f"Emails_{direction}": connector(OUTLOOK, "GetEmailsV3", {
                "mailboxAddress": "@" + BOX, "folderPath": folder, "fetchOnlyUnread": False, "includeAttachments": False, "top": 500,
                "searchQuery": "received>=@{formatDateTime(addDays(outputs('Look_back_to'), -1), 'yyyy-MM-dd')}"}),
            f"Missing_{direction}": query(f"body('Emails_{direction}')?['value']",  # the last 15 minutes still belong to the capture flows
                "and(not(contains(body('Logged_IDs'), take(item()?['internetMessageId'], 255))), greaterOrEquals(ticks(item()?['receivedDateTime']), ticks(outputs('Look_back_to'))), "
                "less(ticks(item()?['receivedDateTime']), ticks(addMinutes(utcNow(), -15))))"),
            loop: {"type": "Foreach", "foreach": f"@body('Missing_{direction}')", "runtimeConfiguration": {"concurrency": {"repetitions": 1}},
                   "actions": chain(log_row(lambda field, loop=loop: f"items('{loop}')?['{field}']", direction, f"Text_{direction}"))},
        }
    days = f"sub({weekdays_until(local('utcNow()'))}, {weekdays_until(local('item()?[' + chr(39) + 'CELastEmail' + chr(39) + ']'))})"
    link = f"concat('<a href=\"', {SITE}, '/Lists/Enquiries/DispForm.aspx?ID=', string(item()?['Id']), '\">', item()?['Title'], '</a>')"
    event = "concat(coalesce(item()?['CEEventType'], 'Event'), if(empty(item()?['CEEventDate']), '', concat(' on ', formatDateTime(addHours(item()?['CEEventDate'], 12), 'd MMMM yyyy', 'en-US'))))"
    waiting = "length(body('Emails_to_check')?['value'])"
    late = "length(body('Late_enquiries'))"
    reminder = {
        "Reminder_setting": rest("GET", f"{items('Settings')}?$select=CEValue&$top=1&$filter=Title eq 'Reminder after working days'"),
        "Limit": compose("@int(trim(coalesce(first(body('Reminder_setting')?['value'])?['CEValue'], '1')))"),
        "Open_enquiries": rest("GET", f"{items('Enquiries')}?$select=Id,Title,CECustomer,CEEventType,CEEventDate,CELastEmail&$orderby=CELastEmail&$top=500&$filter=(CEStage eq 'New' or CEStage eq 'Proposal sent') and CELastFrom eq 'Customer'"),
        "Late_enquiries": query("body('Open_enquiries')?['value']", f"and(not(empty(item()?['CELastEmail'])), greaterOrEquals({days}, outputs('Limit')))"),
        "Lines": select("body('Late_enquiries')", f"@concat('<li>', {link}, ': ', {escaped('coalesce(item()?[' + chr(39) + 'CECustomer' + chr(39) + '], ' + chr(39) * 2 + ')')}, ', ', {event}, ', waiting ', string({days}), if(equals({days}, 1), ' working day', ' working days'), '</li>')"),
        "Emails_to_check": rest("GET", f"{items('Email log')}?$select=Id&$top=500&$filter=CEStatus eq 'Needs checking'"),
        "Something_to_report": condition(f"or(greater({late}, 0), greater({waiting}, 0))", {"Send_the_reminder": {"runAfter": {}, **connector(TEAMS, "PostMessageToConversation", {
            "poster": "Flow bot", "location": "Channel", "body/recipient/groupId": "@" + TEAM, "body/recipient/channelId": "@" + CHANNEL,
            "body/messageBody": f"@concat(if(greater({late}, 0), concat('<p><b>Customers waiting for our answer: ', string({late}), '</b></p><ul>', join(body('Lines'), ''), '</ul>'), ''), "
                                f"if(greater({waiting}, 0), concat('<p><b>Emails to check: ', string({waiting}), '</b> <a href=\"', {SITE}, '/Lists/EmailLog/Needs%20checking.aspx\">Open the list</a></p>'), ''))"})}}),
    }
    trigger = {"Every_working_day": {"type": "Recurrence", "recurrence": {
        "frequency": "Week", "interval": 1, "timeZone": "{{TIME_ZONE}}",
        "schedule": {"weekDays": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"], "hours": ["9"], "minutes": [0]}}}}
    return flow("Enquiry - Daily check", "Monday to Friday at 9:00: adds emails missing from the log, and reminds the team of customers who are waiting for an answer.", trigger, {
        "Work": {"type": "Scope", "runAfter": {}, "description": "The two parts don't depend on each other: if one fails, the other still does its work.", "actions": {
            "Catch_up": {"type": "Scope", "runAfter": {}, "actions": chain(catch_up)},
            "Reminder": {"type": "Scope", "runAfter": {}, "actions": chain(reminder)}}},
        "When_the_flow_fails": {"type": "Scope", "runAfter": {"Work": FAILED}, "actions": chain({
            "Tell_the_team": alert("The daily check did not finish.", "'The reminder or the search for missing emails failed.'", f"concat({RUN_LINK})", "Open the flow run"),
            "Stop_as_failed": stop("DailyCheckFailed", "The daily check did not finish.")})}})


FLOWS = {
    "email-received": lambda: capture("Enquiry - Email received", "Adds every email that arrives in the enquiries mailbox to the Email log. Nothing else.", "Inbox", "In"),
    "email-sent": lambda: capture("Enquiry - Email sent", "Adds every email the team sends from the enquiries mailbox to the Email log. Nothing else.", "SentItems", "Out"),
    "process-email-log": process,
    "daily-check": daily_check,
}


def text(name: str) -> str:
    return json.dumps(FLOWS[name](), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    for each in FLOWS:
        (FOLDER / f"{each}.json").write_text(text(each), encoding="utf-8", newline="\n")
        print("written", each)
