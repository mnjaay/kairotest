*** Settings ***
Library    Browser

*** Variables ***
# Defaults for running a file directly with `robot`;
# kairotest replaces them with the selected environment's values.
${BASE_URL}    file:///
${BROWSER}     chromium
${HEADLESS}    ${True}
${USERNAME}    demo
${PASSWORD}    demo

*** Keywords ***
Open The Site
    New Browser    ${BROWSER}    headless=${HEADLESS}
    New Page       ${BASE_URL}

Sign In
    [Arguments]    ${username}    ${password}
    Fill Text      id=username    ${username}
    Fill Secret    id=password    $password
    Click          id=sign_in
