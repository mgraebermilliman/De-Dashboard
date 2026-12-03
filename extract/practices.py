"""Practice (department) lookups.

The practice of a person is the department on their own Freshservice account. When the API key can't read that
record (HTTP 403 on Kevin's key), the practice comes from Active Directory by email, using SPARK's practice OUs.
Both tables are copied from SPARK (IT-SPARK repo, Services/DriveMappings.cs and Services/GroupMappings.cs).
"""

import base64
import re
import subprocess

# Freshservice department ID -> name (SPARK DriveMappings.DepartmentNames).
DEPARTMENT_NAMES = {
    14000218908: "CMH", 14000233347: "DSM", 14000291100: "EBC", 14000110133: "Health Research",
    14000093784: "IntelliScript", 14000371442: "MARA", 14000112231: "MicroInsurance",
    14000093799: "Milwaukee Joint", 14000093798: "Philadelphia Health", 14000093783: "Philadelphia Life",
    14000342856: "Pluritem", 14000110491: "Portland Maine Health", 14000110088: "Omaha - Health & Welfare",
    14000110091: "SEATH", 14000110085: "Tampa Health (190)", 14000143736: "Tampa Individual Health (130)",
    14000110101: "Minneapolis Health", 14000110123: "MFP",
}

# Practice admin OU codes (SPARK GroupMappings.PracticeToAdminOUMap values).
PRACTICE_OUS = {
    "CMH", "DSM", "EBACM", "EBC", "HISC", "HRT", "INT", "MARA", "MIC", "MILWM", "MILWO", "OHW", "PHILR",
    "PHILC", "PLU", "SEATH", "SKYS", "TAMPI", "MFP", "TDZ", "MPLSH", "PHILH", "PME", "TAMPH",
}

# Reads e-mail addresses (one per line) on stdin. Prints one tab-separated line per address found: email,
# distinguishedName, title. Read-only.
_AD_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$emails = [Console]::In.ReadToEnd() -split "`r?`n" | Where-Object { $_.Trim() }
$root = [ADSI]'LDAP://DC=milliman,DC=com'
foreach ($email in $emails) {
    $v = ([string]$email) -replace '\\', '\5c' -replace '\*', '\2a' -replace '\(', '\28' -replace '\)', '\29' -replace "`0", '\00'
    $filter = "(&(objectCategory=person)(objectClass=user)(|(mail=$v)(userPrincipalName=$v)))"
    $searcher = New-Object System.DirectoryServices.DirectorySearcher($root, $filter, [string[]]@('distinguishedName', 'title'))
    $result = $searcher.FindOne()
    if ($result) {
        $fields = @($email.Trim(), [string](@($result.Properties['distinguishedname'])[0]), [string](@($result.Properties['title'])[0]))
        [Console]::Out.WriteLine(($fields -replace "[`t`r`n]", ' ') -join "`t")
    }
}
"""

def is_it_title(title: str | None) -> bool:
    """IT staff by AD job title, e.g. "Information Technology Support Intern", "IT Manager", "Help Desk Analyst"."""
    if not title:
        return False
    # "IT" only counts in capitals, so the word "it" in a title doesn't.
    return bool(re.search(r"information technology|help ?desk", title, re.IGNORECASE) or re.search(r"\bIT\b", title))


def practice_from_dn(distinguished_name: str | None) -> str | None:
    """Most specific practice OU in the user's AD path, e.g. 'OU=CMH' -> 'CMH' (SPARK's rule)."""
    if not distinguished_name:
        return None
    codes = [s.strip()[3:].upper() for s in distinguished_name.split(",") if s.strip().upper().startswith("OU=")]
    matches = [code for code in codes if code in PRACTICE_OUS]
    return max(matches, key=len) if matches else None


def ad_people(emails: list[str], timeout: int = 300) -> tuple[dict[str, dict], str | None]:
    """Look up each email in Active Directory. Returns ({email: {"practice", "title"}}, problem message or None)."""
    emails = sorted({e.strip().lower() for e in emails if e and "@" in e})
    if not emails:
        return {}, None
    encoded = base64.b64encode(_AD_SCRIPT.encode("utf-16-le")).decode()
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            input="\n".join(emails), capture_output=True, text=True, timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as err:
        return {}, f"Active Directory lookup unavailable ({type(err).__name__})."
    if proc.returncode != 0:
        first_line = (proc.stderr or "").strip().splitlines()[:1]
        return {}, f"Active Directory lookup failed ({first_line[0][:200] if first_line else 'no details'})."
    found = {}
    for line in (proc.stdout or "").splitlines():
        parts = line.split("\t")
        if len(parts) == 3:
            found[parts[0].lower()] = {"practice": practice_from_dn(parts[1]), "title": parts[2] or None}
    missing = len(emails) - len(found)
    return found, (f"{missing} of {len(emails)} people not found in Active Directory." if missing else None)


# Reads full names (one per line) on stdin. Prints one tab-separated line per name: name, number of matches, and the
# mail, distinguishedName and displayName of the first match. Read-only.
_AD_NAME_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
function Esc([string]$s) { $s -replace '\\', '\5c' -replace '\*', '\2a' -replace '\(', '\28' -replace '\)', '\29' -replace "`0", '\00' }
$names = [Console]::In.ReadToEnd() -split "`r?`n" | Where-Object { $_.Trim() }
$root = [ADSI]'LDAP://DC=milliman,DC=com'
foreach ($name in $names) {
    $parts = @($name.Trim() -split '\s+')
    $terms = "(displayName=$(Esc ($parts -join ' ')))"
    if ($parts.Count -ge 2) {
        $terms += "(&(givenName=$(Esc $parts[0]))(sn=$(Esc (($parts | Select-Object -Skip 1) -join ' '))))"
        $terms += "(&(givenName=$(Esc (($parts | Select-Object -SkipLast 1) -join ' ')))(sn=$(Esc $parts[-1])))"
        # A middle name that AD doesn't hold ("Mary Ann Lee" filed as Mary Lee).
        $terms += "(&(givenName=$(Esc $parts[0]))(sn=$(Esc $parts[-1])))"
    }
    $filter = "(&(objectCategory=person)(objectClass=user)(|$terms))"
    $searcher = New-Object System.DirectoryServices.DirectorySearcher($root, $filter, [string[]]@('mail', 'distinguishedName', 'displayName'))
    $searcher.SizeLimit = 5
    $hits = @($searcher.FindAll())
    $mail = $dn = $display = ''
    if ($hits.Count) {
        $p = $hits[0].Properties
        $mail = [string](@($p['mail'])[0]); $dn = [string](@($p['distinguishedname'])[0]); $display = [string](@($p['displayname'])[0])
    }
    $fields = @($name.Trim(), $hits.Count, $mail, $dn, $display)
    [Console]::Out.WriteLine(($fields -replace "[`t`r`n]", ' ') -join "`t")
}
"""


def ad_people_by_name(names: list[str], timeout: int = 300) -> tuple[dict[str, dict], str | None]:
    """Find each full name in Active Directory. Returns ({name: person} for names matching exactly one employee
    with an email, problem message or None). A one-word name or a name shared by several people gives nothing."""
    names = sorted({n.strip() for n in names if n and len(n.split()) >= 2})
    if not names:
        return {}, None
    encoded = base64.b64encode(_AD_NAME_SCRIPT.encode("utf-16-le")).decode()
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            input="\n".join(names), capture_output=True, text=True, timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as err:
        return {}, f"Active Directory name lookup unavailable ({type(err).__name__})."
    if proc.returncode != 0:
        first_line = (proc.stderr or "").strip().splitlines()[:1]
        return {}, f"Active Directory name lookup failed ({first_line[0][:200] if first_line else 'no details'})."
    found = {}
    for line in (proc.stdout or "").splitlines():
        parts = line.split("\t")
        if len(parts) == 5 and parts[1] == "1" and "@" in parts[2]:
            found[parts[0]] = {"name": parts[4] or parts[0], "email": parts[2], "department": practice_from_dn(parts[3])}
    missing = len(names) - len(found)
    return found, (f"{missing} of {len(names)} names from ticket notes or subjects not matched to one employee "
                   f"in Active Directory." if missing else None)
