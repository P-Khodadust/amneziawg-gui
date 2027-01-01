import QtQuick
import QtQuick.Shapes
import QtQuick.Templates as T

Window {
    id: root
    required property QtObject backend
    readonly property var now: backend.state
    readonly property var tunnel: backend.tunnel
    readonly property color ink: "#25292e"
    readonly property color muted: "#525a63"
    readonly property color blue: "#1f4fe0"
    readonly property color red: "#a3271b"
    readonly property color unlit: "#bcc3c9"
    readonly property color glass: "#1b1e23"
    readonly property color glassText: "#f4f6f8"
    readonly property color glassMuted: "#a9b1b9"
    property string page: "home"
    property string draftOld  // the tunnel being edited, or "" for a new one

    function home() { page = "home" }
    function back() { page = page === "log" || page === "editor" && draftOld ? "settings" : page === "editor" ? "add" : "home" }
    function open(name) { backend.open_tunnel(name); page = "settings" }

    width: 400; height: 700
    minimumWidth: 400; maximumWidth: 400; minimumHeight: 660
    visible: true
    title: "AmneziaWG"
    onPageChanged: toastTimer.stop()
    onClosing: close => { if (backend.inTray) { close.accepted = false; hide() } }  // Quit is in the tray menu

    Connections {
        target: root.backend
        function onWanted() { root.show(); root.raise(); root.requestActivate() }
        function onDrafted(old, name, text, commands) {
            root.draftOld = old; commandsNote.text = commands; nameField.text = name; configField.text = text; root.page = "editor"
            nameField.forceActiveFocus()
        }
        function onSaved() { root.home() }
        function onRemoved() { root.home() }
        function onToast(text) { toast.text = text; toastTimer.restart() }
    }
    Shortcut { sequences: [StandardKey.Cancel]; enabled: root.page !== "home"; onActivated: root.back() }
    Shortcut { sequences: [StandardKey.Paste]; enabled: root.page === "home" || root.page === "add"; onActivated: root.backend.paste() }

    component Label: Text {
        font.family: "Nimbus Sans"; font.pixelSize: 13; color: root.ink; textFormat: Text.PlainText
    }

    component FocusRing: Rectangle {
        anchors.fill: parent; anchors.margins: -4
        color: "transparent"; border.color: root.blue; border.width: 2
    }

    component Icon: Shape {
        id: icon
        property string path
        property color color: root.ink
        property real size: 16
        width: size; height: size
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: icon.color; strokeWidth: 1.7; fillColor: "transparent"
            capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin
            scale: Qt.size(icon.size / 24, icon.size / 24)
            PathSvg { path: icon.path }
        }
    }
    readonly property var icons: ({
        plus: "M5 12h14M12 5v14", back: "M15 18l-6-6 6-6", log: "M3 5h.01M3 12h.01M3 19h.01M8 5h13M8 12h13M8 19h13",
        sliders: "M20 7h-9M14 17H5M20 17a3 3 0 1 1-6 0 3 3 0 0 1 6 0M10 7a3 3 0 1 1-6 0 3 3 0 0 1 6 0"
    })

    component Key: T.AbstractButton {
        id: key
        property string glyph
        property color textColor: root.ink
        height: 46
        opacity: enabled ? 1 : .5
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        background: Item {
            FocusRing { radius: 11; visible: key.visualFocus }
            Rectangle { anchors.fill: parent; anchors.topMargin: 2; radius: 7; color: "#9ea6ae" }
            Rectangle {
                y: key.down ? 2 : 0; width: parent.width; height: parent.height - 3; radius: 7; border.color: "#b3bac1"
                Behavior on y { NumberAnimation { duration: 70 } }
                gradient: Gradient {
                    GradientStop { position: 0; color: key.down ? "#dde1e5" : key.hovered ? "#ffffff" : "#f7f9fa" }
                    GradientStop { position: 1; color: key.down ? "#e8ebee" : "#e2e6ea" }
                }
                Row {
                    anchors.centerIn: parent; spacing: 8
                    Icon { visible: key.glyph; path: root.icons[key.glyph] ?? ""; size: 15; anchors.verticalCenter: parent.verticalCenter }
                    Label {
                        visible: key.display !== T.AbstractButton.IconOnly
                        text: key.text; color: key.textColor; font.pixelSize: 12; font.bold: true
                    }
                }
            }
        }
    }

    component Slide: T.AbstractButton {
        id: slide
        property bool on
        width: 64; height: 36
        opacity: enabled ? 1 : .5
        Accessible.role: Accessible.CheckBox
        Accessible.checked: on
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        background: Rectangle {
            radius: 7; color: "#a5adb5"
            FocusRing { radius: 11; visible: slide.visualFocus }
            Rectangle { x: 11; y: 16; width: 12; height: 4; radius: 2; color: root.blue; visible: slide.on }
            Rectangle {
                x: slide.on ? 31 : 3; y: 3; width: 30; height: 30; radius: 5
                Behavior on x { NumberAnimation { duration: 110; easing.type: Easing.OutCubic } }
                gradient: Gradient { GradientStop { position: 0; color: "#fbfcfd" } GradientStop { position: 1; color: "#dfe3e7" } }
            }
        }
    }

    component Glass: Rectangle {  // the recessed dark screen
        radius: 8; color: root.glass
        Rectangle { anchors.fill: parent; anchors.bottomMargin: -1; radius: 8; color: "#bfffffff"; z: -1 }
        Rectangle {
            width: parent.width; height: 12; radius: 8
            gradient: Gradient { GradientStop { position: 0; color: "#8c000000" } GradientStop { position: 1; color: "#00000000" } }
        }
    }

    component Rule: Item {
        height: 2
        Rectangle { width: parent.width; height: 1; color: "#b3bac1" }
        Rectangle { y: 1; width: parent.width; height: 1; color: "#80ffffff" }
    }

    component Header: Item {
        property string title
        property string note
        x: 26; y: 22; width: 348; height: 40
        Key { width: 46; height: 40; glyph: "back"; text: "Back"; display: T.AbstractButton.IconOnly; onClicked: root.back() }
        Label {
            x: 60; anchors.verticalCenter: parent.verticalCenter; width: 180; elide: Text.ElideRight
            text: parent.title; font.pixelSize: 19; font.bold: true
        }
        Label { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: parent.note; color: root.muted }
    }

    component Scroll: T.ScrollBar {
        padding: 3
        visible: size < 1
        contentItem: Rectangle { implicitWidth: 5; radius: 2.5; color: "#59ffffff" }
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient { GradientStop { position: 0; color: "#e3e7eb" } GradientStop { position: 1; color: "#ccd2d8" } }
    }

    // ---- Home: one screen, and one switch per tunnel
    Item {
        anchors.fill: parent
        visible: root.page === "home"

        Label { x: 26; y: 22; text: "AmneziaWG"; font.pixelSize: 19; font.bold: true }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 26; y: 27; spacing: 7
            Rectangle {
                y: 4; width: 8; height: 8; radius: 4
                color: ({on: root.blue, busy: root.blue, bad: "#d2382a"})[root.now.lamp] ?? "#8f979f"
                SequentialAnimation on opacity {
                    running: root.now.lamp === "busy"; loops: Animation.Infinite; alwaysRunToEnd: true
                    NumberAnimation { to: .2; duration: 300 }
                    NumberAnimation { to: 1; duration: 300 }
                }
            }
            Label { text: root.now.status }
        }

        Glass {
            id: screen
            x: 26; width: 348
            anchors.top: parent.top; anchors.topMargin: 63; anchors.bottom: rows.top; anchors.bottomMargin: 16

            Label {
                id: where
                x: 20; y: 20; width: parent.width - 40; text: root.now.title; color: root.glassText
                font.pixelSize: 34; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 20; font.bold: true
            }
            Label {
                id: detail
                x: 20; y: 67; width: parent.width - 40; text: root.now.detail; color: root.glassMuted; font.pixelSize: 14
                wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight
            }
            Row {
                id: figures
                x: 20; anchors.top: detail.bottom; anchors.topMargin: 18; spacing: 22
                visible: root.now.live
                Repeater {
                    model: [["Download", "down", "#f4f6f8"], ["Upload", "up", "#9db4ff"], ["Delay", "delay", "#f4f6f8"]]
                    Column {
                        required property var modelData
                        width: 88; spacing: 2
                        Label { text: modelData[0]; color: root.glassMuted; font.pixelSize: 12 }
                        Label { text: root.now[modelData[1]]; color: modelData[2]; font.pixelSize: 17; font.bold: true }
                    }
                }
            }
            Label {
                x: 20; width: parent.width - 40; color: "#ffc46b"; wrapMode: Text.Wrap; text: root.now.warning
                anchors.top: figures.visible ? figures.bottom : detail.bottom; anchors.topMargin: 12
            }
            Shape {
                id: graph
                readonly property real peak: Math.max(10240, ...root.now.rx, ...root.now.tx)  // idle chatter stays flat
                function line(data) {
                    const step = width / 59, x0 = width - step * (data.length - 1)
                    return data.map((v, i) => Qt.point(x0 + i * step, height - 9 - (height - 12) * v / peak))
                }
                function area(points) {  // closed along the screen's rounded bottom corners
                    if (points.length < 2) return []
                    const left = points[0].x, w = width, h = height
                    return [...points, Qt.point(w, h - 8), Qt.point(w - 2.3, h - 2.3), Qt.point(w - 8, h),
                            ...(left < 8 ? [Qt.point(8, h), Qt.point(2.3, h - 2.3), Qt.point(0, h - 8)] : [Qt.point(left, h)]), points[0]]
                }
                readonly property var down: line(root.now.rx)
                width: parent.width; anchors.bottom: parent.bottom
                height: Math.max(40, Math.min(170, parent.height - 190))
                visible: root.now.live
                preferredRendererType: Shape.CurveRenderer
                Accessible.role: Accessible.Graphic
                Accessible.name: "Traffic in the last minute"
                ShapePath { strokeColor: "transparent"; fillColor: "#21f4f6f8"; PathPolyline { path: graph.area(graph.down) } }
                ShapePath { strokeColor: root.glassText; strokeWidth: 2; fillColor: "transparent"; joinStyle: ShapePath.RoundJoin; PathPolyline { path: graph.down } }
                ShapePath { strokeColor: "#7f9bff"; strokeWidth: 2; fillColor: "transparent"; joinStyle: ShapePath.RoundJoin; PathPolyline { path: graph.line(root.now.tx) } }
            }
        }

        ListView {
            id: rows
            x: 26; width: 362; height: 66 * Math.min(4, count)  // wider than its rows: the scroll bar sits beside them
            anchors.bottom: homeKeys.top; anchors.bottomMargin: 20
            clip: contentHeight > height
            boundsBehavior: Flickable.StopAtBounds
            model: root.backend.names
            T.ScrollBar.vertical: T.ScrollBar {
                visible: size < 1
                contentItem: Rectangle { implicitWidth: 4; radius: 2; color: "#8f979f" }
            }
            delegate: Item {
                id: row
                required property string modelData
                readonly property var info: root.now.rows[modelData] ?? ({on: false, used: ""})
                width: 348; height: 66
                Rule { width: parent.width }
                Label { y: 14; width: 210; elide: Text.ElideRight; text: row.modelData; font.pixelSize: 17; font.bold: true }
                Label { y: 37; text: row.info.used; color: root.muted }
                T.AbstractButton {
                    id: gear
                    x: 232; y: 13; width: 40; height: 40
                    text: row.modelData + " settings"
                    onClicked: root.open(row.modelData)
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    background: Item {
                        FocusRing { radius: 9; visible: gear.visualFocus }
                        Icon { anchors.centerIn: parent; size: 20; path: root.icons.sliders; color: gear.hovered ? root.ink : root.muted }
                    }
                }
                Slide { x: 284; y: 15; text: row.modelData; on: row.info.on; onClicked: root.backend.toggle(row.modelData) }
            }
        }

        Row {
            id: homeKeys
            x: 26; anchors.bottom: parent.bottom; anchors.bottomMargin: 24; spacing: 9
            Key { width: 348; text: "Add a tunnel"; glyph: "plus"; onClicked: root.page = "add" }
        }
    }

    // ---- Add: a file, the clipboard, or a drop anywhere in the window
    Item {
        anchors.fill: parent
        visible: root.page === "add"
        Header { title: "Add a tunnel" }
        Glass {
            x: 26; width: 348; anchors.top: parent.top; anchors.topMargin: 80; anchors.bottom: addKeys.top; anchors.bottomMargin: 18
            border.color: drop.containsDrag ? "#7f9bff" : "transparent"; border.width: 2
            Column {
                x: 20; width: parent.width - 40; anchors.verticalCenter: parent.verticalCenter; spacing: 12
                Label { width: parent.width; text: "Drop a .conf file here"; color: root.glassText; font.pixelSize: 24; font.bold: true }
                Label {
                    width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.25; color: root.glassMuted; font.pixelSize: 14
                    text: "Or copy a config or a vpn:// link from the Amnezia app, and paste it.\n\nYou can read it and name the tunnel before it is saved."
                }
            }
        }
        Row {
            id: addKeys
            x: 26; anchors.bottom: parent.bottom; anchors.bottomMargin: 24; spacing: 9
            Key { width: 169.5; text: "Open a file"; onClicked: root.backend.open_file() }
            Key { width: 169.5; text: "Paste"; onClicked: root.backend.paste() }
        }
    }

    // ---- Editor: for new tunnels, and for changing or renaming one
    Item {
        anchors.fill: parent
        visible: root.page === "editor"
        Header { title: root.draftOld ? "Edit " + root.draftOld : "New tunnel" }
        Label { x: 26; y: 91; text: "Name"; font.bold: true }
        Rectangle {
            x: 80; y: 80; width: 294; height: 38; radius: 7; color: "#f7f9fa"
            border.color: nameField.activeFocus ? root.blue : "#9ea6ae"; border.width: nameField.activeFocus ? 2 : 1
            T.TextField {
                id: nameField
                anchors.fill: parent; leftPadding: 12; rightPadding: 12; verticalAlignment: TextInput.AlignVCenter
                font.family: "Nimbus Sans"; font.pixelSize: 15; color: root.ink; selectionColor: root.blue; selectByMouse: true
                maximumLength: 15
                validator: RegularExpressionValidator { regularExpression: /[A-Za-z0-9_][A-Za-z0-9_.-]*/ }
                Accessible.name: "Tunnel name"
                onAccepted: saveKey.clicked()
            }
        }
        Label {
            id: commandsNote
            x: 26; y: 128; width: 348; color: root.red; wrapMode: Text.Wrap; maximumLineCount: 5; elide: Text.ElideRight
        }
        Glass {
            x: 26; width: 348; anchors.top: parent.top; anchors.topMargin: commandsNote.text ? 138 + commandsNote.height : 132; anchors.bottom: editorKeys.top; anchors.bottomMargin: 18
            border.color: configField.activeFocus ? "#7f9bff" : "transparent"; border.width: 2
            Flickable {
                anchors.fill: parent; anchors.margins: 3
                clip: true; boundsBehavior: Flickable.StopAtBounds
                T.ScrollBar.vertical: Scroll {}
                T.TextArea.flickable: T.TextArea {
                    id: configField
                    padding: 13; rightPadding: 15
                    font.family: "Noto Sans Mono"; font.pixelSize: 12; color: root.glassText
                    selectionColor: root.blue; selectedTextColor: "#ffffff"; selectByMouse: true
                    wrapMode: TextEdit.WrapAnywhere; textFormat: TextEdit.PlainText
                    Accessible.name: "Config"
                    KeyNavigation.priority: KeyNavigation.BeforeItem
                    KeyNavigation.tab: cancelKey
                }
            }
        }
        Row {
            id: editorKeys
            x: 26; anchors.bottom: parent.bottom; anchors.bottomMargin: 24; spacing: 9
            Key { id: cancelKey; width: 169.5; text: "Cancel"; onClicked: root.back() }
            Key { id: saveKey; width: 169.5; text: "Save"; onClicked: root.backend.save(root.draftOld, nameField.text, configField.text) }
        }
    }

    // ---- Settings of one tunnel
    Item {
        id: settings
        readonly property string name: root.tunnel.name ?? ""
        anchors.fill: parent
        visible: root.page === "settings"
        Header {
            title: settings.name
            note: root.tunnel.speed ? root.tunnel.speed + (root.tunnel.speed === "Testing" ? "" : " download") : ""
        }

        Column {
            x: 26; y: 78; width: 348
            Repeater {
                model: [
                    ["boot", "Start with the computer", "Connects before you log in."],
                    ["reconnect", "Reconnect by itself", "When the server stops answering."],
                    ["webrtc", "Block WebRTC leaks", "WebRTC can't reveal your real address."]
                ]
                Item {
                    id: option
                    required property var modelData
                    width: 348; height: 64
                    Rule { width: parent.width }
                    Column {
                        width: 268; anchors.verticalCenter: parent.verticalCenter; spacing: 3
                        Label { text: option.modelData[1]; font.pixelSize: 15; font.bold: true }
                        Label { width: parent.width; text: option.modelData[2]; color: root.muted; wrapMode: Text.Wrap }
                    }
                    Slide {
                        x: 284; y: 15; text: option.modelData[1]; on: root.tunnel[option.modelData[0]] ?? false
                        onClicked: root.backend["set_" + option.modelData[0]](settings.name, !on)
                    }
                }
            }
            Item {
                width: 348; height: 86
                Rule { width: parent.width }
                Column {
                    width: 262; anchors.verticalCenter: parent.verticalCenter; spacing: 3
                    Label { text: "Download cap: " + (dial.mbit ? dial.mbit + " Mbit/s" : "off"); font.pixelSize: 15; font.bold: true }
                    Label {
                        width: parent.width; color: root.muted; wrapMode: Text.Wrap
                        text: "Set it just below your real speed, so big downloads don't freeze everything else."
                    }
                }
                T.Dial {
                    id: dial
                    readonly property var caps: root.backend.caps
                    readonly property int mbit: caps[Math.round(value)]
                    x: 284; y: 12; width: 64; height: 64
                    from: 0; to: caps.length - 1; stepSize: 1; snapMode: T.Dial.SnapAlways
                    startAngle: -135; endAngle: 135; wheelEnabled: true; focusPolicy: Qt.StrongFocus
                    Accessible.name: "Download cap"
                    Accessible.description: mbit ? mbit + " Mbit/s" : "off"
                    // Set by hand, because a binding on value fights the user's own turns
                    function follow() { commit.stop(); value = Math.max(0, caps.indexOf(root.backend.tunnel.cap ?? 0)) }
                    Connections { target: root.backend; function onTunnelChanged() { if (!dial.pressed) dial.follow() } }
                    // not onMoved: the wheel doesn't emit it. And not mbit: it still has the old value here.
                    onValueChanged: caps[Math.round(value)] === root.backend.tunnel.cap ? commit.stop() : commit.restart()
                    HoverHandler { cursorShape: dial.pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor }
                    background: Item {
                        FocusRing { radius: 36; visible: dial.visualFocus }
                        Rectangle { x: -2; y: 2; width: 68; height: 68; radius: 34; color: "#14000000" }
                        Rectangle {
                            anchors.fill: parent; radius: 32
                            gradient: Gradient { GradientStop { position: 0; color: "#565d66" } GradientStop { position: 1; color: "#1b1e23" } }
                        }
                        Rectangle {
                            anchors.fill: parent; anchors.margins: 5; radius: 27; border.color: "#17191d"
                            gradient: Gradient { GradientStop { position: 0; color: "#292d32" } GradientStop { position: 1; color: "#3c4249" } }
                        }
                    }
                    handle: Item {
                        width: 64; height: 64
                        rotation: -135 + 270 * Math.round(dial.value) / (dial.caps.length - 1)
                        Behavior on rotation { NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
                        Rectangle { x: 30.5; y: 8; width: 3; height: 13; radius: 1.5; antialiasing: true; color: root.glassText }
                    }
                    Timer {  // changing it asks for the password, so wait until the knob has come to rest
                        id: commit
                        interval: 1200
                        onTriggered: dial.pressed ? restart() : root.backend.set_cap(settings.name, dial.mbit)
                    }
                }
            }
            Rule { width: parent.width }
        }

        Label { x: 26; y: 368; text: "Data used, " + (root.tunnel.unit ?? "MB"); font.pixelSize: 15; font.bold: true }
        Row {
            x: 26; y: 394; spacing: 10
            Repeater {
                model: root.tunnel.days ?? []
                Column {
                    id: day
                    required property var modelData
                    required property int index
                    width: 288 / 7; spacing: 3
                    Repeater {
                        model: 12
                        Rectangle {
                            required property int index
                            width: day.width; height: 5; radius: 1.5
                            color: 12 - index > day.modelData.level ? root.unlit : day.index === 6 ? root.blue : root.muted
                        }
                    }
                    Item { width: 1; height: 1 }
                    Label { anchors.horizontalCenter: parent.horizontalCenter; text: day.modelData.amount; font.pixelSize: 12; font.bold: true }
                    Label { anchors.horizontalCenter: parent.horizontalCenter; text: day.modelData.day; font.pixelSize: 12; color: root.muted }
                }
            }
        }

        Row {
            x: 26; anchors.bottom: lastKeys.top; anchors.bottomMargin: 10; spacing: 9
            Key { width: 110; text: "Edit, rename"; onClicked: root.backend.edit(settings.name) }
            Key { width: 110; text: "Export"; onClicked: root.backend.export(settings.name) }
            Key { width: 110; text: "Speed test"; enabled: root.tunnel.speed !== "Testing"; onClicked: root.backend.speed_test(settings.name) }
        }
        Row {
            id: lastKeys
            x: 26; anchors.bottom: parent.bottom; anchors.bottomMargin: 24; spacing: 9
            Key { width: 169.5; text: "Log"; glyph: "log"; onClicked: { root.backend.load_log(settings.name); root.page = "log" } }
            Key {
                id: removeKey
                property bool sure
                width: 169.5; text: sure ? "Press again to remove" : "Remove tunnel"; textColor: root.red
                onClicked: { if (sure) root.backend.remove(settings.name); sure = !sure }
                Timer { running: removeKey.sure; interval: 4000; onTriggered: removeKey.sure = false }
            }
        }
    }

    // ---- Log
    Item {
        anchors.fill: parent
        visible: root.page === "log"
        Header { title: settings.name + " log" }
        Glass {
            x: 26; width: 348; anchors.top: parent.top; anchors.topMargin: 80; anchors.bottom: logKeys.top; anchors.bottomMargin: 18
            Flickable {
                id: logView
                anchors.fill: parent; anchors.margins: 14; anchors.rightMargin: 4
                contentHeight: logText.height; clip: true; boundsBehavior: Flickable.StopAtBounds
                T.ScrollBar.vertical: Scroll {}
                TextEdit {
                    id: logText
                    width: logView.width - 14; text: root.backend.log; readOnly: true; selectByMouse: true
                    font.family: "Noto Sans Mono"; font.pixelSize: 11; color: root.glassText; selectionColor: root.blue
                    wrapMode: TextEdit.Wrap; textFormat: TextEdit.PlainText
                    onHeightChanged: logView.contentY = Math.max(0, height - logView.height)  // newest at the bottom
                }
            }
        }
        Row {
            id: logKeys
            x: 26; anchors.bottom: parent.bottom; anchors.bottomMargin: 24; spacing: 9
            Key { width: 169.5; text: "Refresh"; onClicked: root.backend.load_log(settings.name) }
            Key { width: 169.5; text: "Copy"; onClicked: root.backend.copy(root.backend.log) }
        }
    }

    DropArea {
        id: drop
        anchors.fill: parent
        onDropped: event => { root.backend.drop(event.urls, event.text); event.accept() }
    }

    Rectangle {  // messages, on every page
        id: toast
        property alias text: toastText.text
        x: 16; width: parent.width - 32; height: toastText.height + 26; radius: 8
        anchors.bottom: parent.bottom; anchors.bottomMargin: 84
        color: root.glass; border.color: "#8f979f"
        opacity: toastTimer.running ? 1 : 0; visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 150 } }
        Label {
            id: toastText
            x: 16; y: 13; width: parent.width - 32; color: root.glassText; font.pixelSize: 14
            wrapMode: Text.Wrap; maximumLineCount: 6; elide: Text.ElideRight
            Accessible.role: Accessible.AlertMessage
            Accessible.name: text
        }
        Timer { id: toastTimer; interval: 7000 }
        TapHandler { onTapped: toastTimer.stop() }
    }
}
