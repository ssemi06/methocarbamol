# Run inside BIOVIA Discovery Studio Visualizer, with both ds-conformer-*.sdf
# files beside this script. Atom numbers in the CSV are 1-based SDF indices.
use strict;
use warnings;
use File::Basename qw(dirname);
use File::Copy qw(copy);
use File::Temp qw(tempdir);
use MdmDiscoveryScript;

my $folder = DiscoveryScript::ScriptPath();
$folder = dirname($folder) if $folder =~ /\.pl$/i;
my $scratch = tempdir('guaifenesin-XXXXXX', TMPDIR => 1, CLEANUP => 1);
my @pairs = (
    ['O3', 'C10'], ['O3', 'C8'], ['O3', 'O4'], ['O4', 'C9'], ['O4', 'C8'],
    ['O3', 'O1'], ['O3', 'O2'],
);
my @rows = ('conformer,atom_1,atom_2,sdf_index_1,sdf_index_2,group,distance_A');

for my $number ('01', '10') {
    my $input = "ds-conformer-$number.sdf";
    copy("$folder/$input", "$scratch/$input") or die "Copy $input: $!";
    my $doc = DiscoveryScript::Open("$scratch/$input");
    my (%atoms, %indices, %element_count);
    my $index = 0;
    for my $atom (@{$doc->Atoms}) {
        my $element = $atom->ElementSymbol;
        my $label = $element . ++$element_count{$element};
        $atom->Name($label);
        $atoms{$label} = $atom;
        $indices{$label} = ++$index;
    }
    die "Unexpected guaifenesin atom order in $input" unless
        $index == 28 && join(',', @indices{qw(O1 O2 C8 C9 O3 C10 O4)}) eq '2,9,10,11,12,13,14';

    for my $pair (@pairs) {
        my ($a, $b) = @$pair;
        my $monitor = $doc->CreateDistanceMonitor($atoms{$a}, $atoms{$b});
        $monitor->Name("$a-$b");
        my $group = $b eq 'O1' || $b eq 'O2' ? 'ether_check' : 'requested';
        push @rows, join(',', int($number), $a, $b, $indices{$a}, $indices{$b},
                         $group, sprintf('%.6f', $monitor->Distance));
        $monitor->SetInvisible();  # Retain in the editable scene; keep the CPK export clear.
    }

    $doc->IsGraphicsViewShown(1);
    $doc->BackgroundColor(Mdm::Color::Create(255, 255, 255));
    $doc->ProjectionMode(Mdm::projectionModeOrthographic);
    $doc->GraphicsQuality(Mdm::graphicsQualityHigh);
    $doc->MaterialAmbient(0.16);
    $doc->MaterialSpecular(-0.18);
    $doc->DeselectAll();
    $doc->SetAtomDisplayStyle({DisplayStyle => Mdm::styleAtomCPK, CPKScale => 1,
                               UpdateDefaultValues => 0});
    for my $group ([qr/^C/, 102,107,115], [qr/^H/, 226,229,231], [qr/^O[12]$/, 190,68,61],
                   [qr/^O3$/, 255,186,89], [qr/^O4$/, 102,201,240]) {
        my ($match, @rgb) = @$group;
        $doc->DeselectAll();
        for my $label (keys %atoms) {
            $atoms{$label}->Select() if $label =~ $match;
        }
        $doc->SetColor(Mdm::Color::Create(@rgb));
    }
    $doc->DeselectAll();

    # Same right-handed camera frame and magnification in both structures.
    # C8 -> C10 is horizontal; C9 defines the side of the backbone plane.
    my ($c8, $c9, $c10) = map {
        my $point = $_->XYZ;
        [$point->X, $point->Y, $point->Z]
    } @atoms{qw(C8 C9 C10)};
    my $right = unit(subtract($c10, $c8));
    my $arm = subtract($c9, $c8);
    my $in_plane = unit(subtract($arm, scale($right, dot($arm, $right))));
    my $normal = cross($right, $in_plane);
    my $angle = 20 * atan2(1, 1) / 45;
    my $view = [map {cos($angle) * $in_plane->[$_] + sin($angle) * $normal->[$_]} 0..2];
    my $up = cross($view, $right);
    my @matrix;
    for my $i (0..2) {
        push @matrix, $right->[$i], $up->[$i], $view->[$i], 0;
    }
    $doc->DisplayMatrix(Mdm::Matrix4x4::Create(@matrix, 0,0,0,1));
    $doc->FitView();
    $doc->Zoom(13.6);
    $doc->UpdateViews();
    my $base = "$folder/ds-guaifenesin-conf$number";
    $doc->SaveImage({Path => "$base.png", FormatType => 'png', Width => 1200, Height => 850});
    $doc->Save("$base.dsv", 'dsv');
    $doc->Close();
}

open(my $csv, '>', "$folder/ds-monitor-distances.csv") or die "Write CSV: $!";
print {$csv} join("\n", @rows), "\n";
close($csv) or die "Close CSV: $!";

sub subtract { my ($a, $b) = @_; return [map {$a->[$_] - $b->[$_]} 0..2]; }
sub dot { my ($a, $b) = @_; return $a->[0]*$b->[0] + $a->[1]*$b->[1] + $a->[2]*$b->[2]; }
sub scale { my ($v, $s) = @_; return [map {$_ * $s} @$v]; }
sub unit { my ($v) = @_; return scale($v, 1 / sqrt(dot($v, $v))); }
sub cross {
    my ($a, $b) = @_;
    return [$a->[1]*$b->[2] - $a->[2]*$b->[1], $a->[2]*$b->[0] - $a->[0]*$b->[2],
            $a->[0]*$b->[1] - $a->[1]*$b->[0]];
}
