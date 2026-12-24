Name:           mediaforge
Version:        2.5.2
Release:        1%{?dist}
Summary:        Kompletní mediální nástroj (video/audio konverze, titulky, ID3)

License:        MIT
URL:            https://example.com/mediaforge
BuildArch:      noarch

# SOURCE_ROOT je předán přes: rpmbuild --define "source_root /cesta/k/build"
%define source_root %{getenv:SOURCE_ROOT}

Requires:       python3 >= 3.10
Requires:       python3-pyqt6
Requires:       ffmpeg
Recommends:     python3-mutagen

%description
Video converter s GPU akcelerací (VAAPI/NVENC), audio converter,
hromadné vypalování titulků, extrakce titulků z MKV, ID3 tag fixer
a přejmenovávač souborů – vše v jedné PyQt6 aplikaci.

%install
rm -rf %{buildroot}
mkdir -p %{buildroot}/opt/mediaforge
mkdir -p %{buildroot}%{_bindir}
mkdir -p %{buildroot}%{_datadir}/applications
for s in 16 22 24 32 48 64 128 256 512; do
    mkdir -p %{buildroot}%{_datadir}/icons/hicolor/${s}x${s}/apps
done

install -m 644 %{source_root}/src/mediaforge.py %{buildroot}/opt/mediaforge/mediaforge.py
install -m 644 %{source_root}/assets/icon.png   %{buildroot}/opt/mediaforge/icon.png

cat > %{buildroot}%{_bindir}/mediaforge <<'EOF'
#!/bin/sh
exec python3 /opt/mediaforge/mediaforge.py "$@"
EOF
chmod 755 %{buildroot}%{_bindir}/mediaforge

install -m 644 %{source_root}/linux/mediaforge.desktop %{buildroot}%{_datadir}/applications/mediaforge.desktop

for s in 16 22 24 32 48 64 128 256 512; do
    install -m 644 %{source_root}/assets/icon_${s}.png \
        %{buildroot}%{_datadir}/icons/hicolor/${s}x${s}/apps/mediaforge.png
done

%files
/opt/mediaforge/mediaforge.py
/opt/mediaforge/icon.png
%{_bindir}/mediaforge
%{_datadir}/applications/mediaforge.desktop
%{_datadir}/icons/hicolor/*/apps/mediaforge.png

%post
update-desktop-database -q %{_datadir}/applications &>/dev/null || :
gtk-update-icon-cache -q %{_datadir}/icons/hicolor &>/dev/null || :

%changelog
* Thu Dec 24 2026 Marek Chromý <marek@example.com> - 2.5.2-1
- Audio stopy po souborech (přednost češtině), profil nahoře, pamatování výstupní složky

* Thu Dec 24 2026 Marek Chromý <marek@example.com> - 2.5.1-1
- Verze 2.5.1 – vzdušnější vzhled, karty souborů s náhledem, odhad velikosti, modul Ořez a spojení

* Thu Dec 24 2026 Marek Chromý <marek@example.com> - 2.5-1
- Verze 2.5 – nové motivy (Mušle, Retro 97, Jantar, Neon), design podle AudioForge, audio profily, náhled titulků, opravy

* Fri Dec 10 2026 Marek Chromý <marek@example.com> - 2.0-1
- Verze 2.0 – nový design, vždy světlé souborové dialogy
* Fri Dec 10 2026 Marek Chromý <marek@example.com> - 1.0-1
- Initial package
