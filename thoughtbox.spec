%global upstream_name ThoughtBox

Name:           thoughtbox
Version:        1.2.0
Release:        1%{?dist}
Summary:        Self-hosted notes, bookmarks, and SMS inbox widget for KDE Plasma 6
License:        MIT
URL:            https://github.com/jpeterson42410/%{upstream_name}
Source0:        %{url}/archive/v%{version}/%{upstream_name}-%{version}.tar.gz

BuildArch:      noarch
BuildRequires:  python3
Requires:       plasma-workspace

%description
ThoughtBox is a lightweight, self-hosted notes, checklists, link bookmark, and
Google Voice SMS-to-Note inbox. This package installs the native pure-QML
KDE Plasma 6 panel widget with pin-open support and one-click copy and paste.

%prep
%autosetup -n %{upstream_name}-%{version}

%build
# Pure QML package; no compilation required.

%install
install -d %{buildroot}%{_datadir}/plasma/plasmoids/org.mylett.thoughtbox
cp -a plasmoid/. %{buildroot}%{_datadir}/plasma/plasmoids/org.mylett.thoughtbox/
find %{buildroot}%{_datadir}/plasma/plasmoids/org.mylett.thoughtbox \
    \( -name '__pycache__' -o -name '*.pyc' \) -exec rm -rf {} +

%check
python3 -m json.tool %{buildroot}%{_datadir}/plasma/plasmoids/org.mylett.thoughtbox/metadata.json >/dev/null

%files
%license LICENSE
%doc README.md docs/GOOGLE_CALENDAR_SETUP.md docs/GOOGLE_VOICE_SETUP.md
%{_datadir}/plasma/plasmoids/org.mylett.thoughtbox/

%changelog
* Wed Dec 30 2026 Jpeterson42410 <Jpeterson42410@users.noreply.github.com> - 1.2.0-1
- Add file & image attachment support to Plasma widget and backend (v1.2.0)

* Wed Dec 30 2026 Jpeterson42410 <Jpeterson42410@users.noreply.github.com> - 1.1.0-1
- Initial Fedora COPR RPM package for ThoughtBox
