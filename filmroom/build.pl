#!/usr/bin/env perl
use v5.32;
use strict;
use warnings;
use utf8;
use Digest::SHA qw(sha256_hex);
use Encode qw(encode);
use File::Basename qw(dirname);
use File::Path qw(make_path);
use File::Spec;
use FindBin qw($Bin);
use JSON::PP qw(decode_json);
use Scalar::Util qw(looks_like_number);

my $fixture = File::Spec->catdir($Bin, '..', 'examples', 'fixture-evidence');
my $out = shift // File::Spec->catdir($Bin, 'dist');
die "Usage: perl filmroom/build.pl [new-output-directory]\n" if @ARGV || -e $out;

sub read_bytes {
    my ($file) = @_;
    open my $fh, '<:raw', $file or die "$file: $!";
    local $/;
    my $data = <$fh>;
    close $fh or die "$file: $!";
    return $data;
}
sub write_bytes {
    my ($file, $data) = @_;
    open my $fh, '>:raw', $file or die "$file: $!";
    print {$fh} $data or die "$file: $!";
    close $fh or die "$file: $!";
}
sub escaped {
    my ($s) = @_;
    $s //= '';
    $s =~ s/&/&amp;/g;
    $s =~ s/</&lt;/g;
    $s =~ s/>/&gt;/g;
    $s =~ s/"/&quot;/g;
    $s =~ s/'/&#39;/g;
    return $s;
}
sub number {
    my ($x) = @_;
    return defined($x) && looks_like_number($x) &&
        $x !~ /nan|infinity|inf/i && abs($x) <= 1_000_000;
}
sub box_record {
    my ($item, $status, $tone, $score) = @_;
    my ($x,$y,$w,$h) = @{$item->{bbox} // []};
    die "Invalid recorded box\n" unless (grep { number($_) } ($x,$y,$w,$h)) == 4 && $w > 0 && $h > 0;
    die "Missing label identifiers\n" unless length($item->{id} // '') && length($item->{category_name} // '');
    return {
        box => sprintf('<rect class="%s" x="%g" y="%g" width="%g" height="%g" rx="4"></rect>', $tone,$x,$y,$w,$h),
        line => sprintf('<li><span class="signal %s" aria-hidden="true"></span><div><strong>%s</strong><small>%s · %s</small></div>%s</li>',
            $tone, escaped($item->{category_name}), $status, escaped($item->{id}), $score),
    };
}
sub inspect_frame {
    my ($fr,$preds,$row) = @_;
    die "Missing or mismatched frame result\n" unless ref($preds) eq 'ARRAY' && $row && $fr->{hash} eq $row->{image_hash};
    my (%truth,%pred,%seen_truth,%seen_pred);
    for (@{$fr->{annotations}}) {
        die "Duplicate ground-truth ID\n" if exists $truth{$_->{id}};
        $truth{$_->{id}} = $_;
    }
    for (@$preds) {
        die "Duplicate prediction ID\n" if exists $pred{$_->{id}};
        $pred{$_->{id}} = $_;
    }
    my @records;
    for my $m (@{$row->{matches}}) {
        my ($tid, $pid) = @{$m}{qw(annotation_id prediction_id)};
        die "Bad match record\n" unless $truth{$tid} && $pred{$pid} && !$seen_truth{$tid}++ && !$seen_pred{$pid}++;
        die "Cross-class match\n" unless $truth{$tid}{category_name} eq $pred{$pid}{category_name};
    }
    for my $id (@{$row->{false_negatives}}) {
        die "Bad missed-label record\n" unless $truth{$id} && !$seen_truth{$id}++;
        push @records, box_record($truth{$id},'Missed label','miss','');
    }
    my %extra;
    for my $id (@{$row->{false_positives}}) {
        die "Bad extra-prediction record\n" unless $pred{$id} && !$seen_pred{$id}++;
        $extra{$id}=1;
    }
    die "Stored counts disagree with finding records\n" unless
        $row->{tp} == @{$row->{matches}} && $row->{fp} == @{$row->{false_positives}} &&
        $row->{fn} == @{$row->{false_negatives}} && keys(%truth) == keys(%seen_truth);
    for my $p (@$preds) {
        my ($status,$tone) = $extra{$p->{id}} ? ('Extra prediction','extra') :
            $seen_pred{$p->{id}} ? ('Matched','match') : ('Not counted','unknown');
        die "Invalid confidence score\n" unless number($p->{score}) && $p->{score} >= 0 && $p->{score} <= 1;
        my $score = sprintf('<span class="score" aria-label="Detector score %.0f%%">%.0f%%</span>',$p->{score}*100,$p->{score}*100);
        push @records, box_record($p,$status,$tone,$score);
    }
    return \@records;
}

my $manifest = decode_json(read_bytes("$fixture/manifest.json"));
sub checked {
    my ($file) = @_;
    my $bytes = read_bytes("$fixture/$file");
    die "Fixture digest mismatch: $file\n" unless sha256_hex($bytes) eq ($manifest->{file_hashes}{$file} // '');
    return $bytes;
}
my $annotations=decode_json(checked('annotations.json'))->{images};
my $metrics=decode_json(checked('metrics.json'));
my %preds = map {$_=>decode_json(checked("predictions_$_.json"))->{predictions}} qw(a b);
my %metrics_map;
for my $side (qw(a b)) {
    for my $row (@{$metrics->{$side}{per_image}}) {
        die "Duplicate metric ID\n" if exists $metrics_map{$side}{$row->{image_id}};
        $metrics_map{$side}{$row->{image_id}}=$row;
    }
}
my %names = (identity=>'Original',brightness_065=>'Dim exposure',brightness_135=>'Bright exposure',
             blur_1=>'Light blur',blur_2=>'Heavy blur',jpeg_35=>'JPEG · 35',jpeg_70=>'JPEG · 70');
my (%used,%images,%findings);
die "No saved frame in fixture\n" unless @$annotations;
for my $fr (@$annotations) {
    my ($id,$key,$hash)= @{$fr}{qw(id transform hash)};
    die "Invalid frame\n" unless $id && $key =~ /\A[a-z0-9_]+\z/ && !$used{$key}++ && $hash =~ /\A[0-9a-f]{64}\z/ &&
        $fr->{width} =~ /\A[1-9][0-9]{0,4}\z/ && $fr->{height} =~ /\A[1-9][0-9]{0,4}\z/;
    my $image_path = "images/$hash.png";
    die "Frame and manifest hashes disagree\n" unless ($manifest->{file_hashes}{$image_path} // '') eq $hash;
    $images{$hash} = checked($image_path);
    for my $side (qw(a b)) {
        $findings{$id}{$side}=inspect_frame($fr,$preds{$side}{$hash},$metrics_map{$side}{$id});
    }
}

sub link_to {
    my ($i,$overlay) = @_;
    return sprintf('f%02d-%s.html#frame-review',$i+1,$overlay?'boxes':'clean');
}
sub title_for {
    my ($fr) = @_;
    return escaped($names{$fr->{transform}} // $fr->{transform});
}
sub render {
    my ($i,$overlay) = @_;
    my $fr = $annotations->[$i];
    my ($title,$total,$number) = (title_for($fr),scalar @$annotations,sprintf('%02d',$i+1));
    my $reel = join '', map {
        my $current = $_ == $i ? ' aria-current="page"' : '';
        sprintf('<li><a href="%s"%s><span>%02d</span>%s</a></li>',link_to($_,$overlay),$current,$_+1,title_for($annotations->[$_]));
    } 0 .. $#$annotations;
    my $prev = $i>0 ? sprintf('<a href="%s" aria-label="Previous frame">←</a>',link_to($i-1,$overlay)) : '<span aria-hidden="true">←</span>';
    my $next = $i<$#$annotations ? sprintf('<a href="%s" aria-label="Next frame">→</a>',link_to($i+1,$overlay)) : '<span aria-hidden="true">→</span>';
    my $toggle = sprintf('<a href="%s">%s overlays</a>',link_to($i,!$overlay),$overlay?'Hide':'Show');
    my $cameras = '';
    my ($w,$h,$hash) = @{$fr}{qw(width height hash)};
    for my $side (qw(a b)) {
        my $name = $side eq 'a' ? 'A · Baseline fixture' : 'B · Comparator fixture';
        my $rows = $findings{$fr->{id}}{$side};
        my $boxes = $overlay ? join('',map {$_->{box}} @$rows) : '';
        my $lines = join '',map {$_->{line}} @$rows;
        my ($tp,$fp,$fn) = @{$metrics_map{$side}{$fr->{id}}}{qw(tp fp fn)};
        $cameras .= <<"CAMERA";
<article class="camera"><h3>$name</h3><figure>
<svg viewBox="0 0 $w $h" role="img" aria-label="The saved $title fixture showing a bottle and a cup. Detection outcomes follow.">
<image href="images/$hash.png" width="$w" height="$h"></image>$boxes
</svg>
<figcaption><dl><div><dt>Matched</dt><dd>$tp</dd></div><div><dt>Extra</dt><dd>$fp</dd></div><div><dt>Missed</dt><dd>$fn</dd></div></dl></figcaption></figure>
<ul class="findings" aria-label="Detection and label detail">$lines</ul></article>
CAMERA
    }
    my $id=escaped($fr->{id});
    return <<"HTML";
<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark"><title>$title | FAILURELOOP Film Room</title>
<link rel="stylesheet" href="court.css"></head>
<body>
<a class="skip" href="#frame-review">Skip to frame review</a>
<header class="mast"><strong>FAILURE<span>LOOP</span></strong><span class="mast-note">COMPUTER VISION / REPLAY DESK</span><a href="https://github.com/rvsin8/failureloop">Project source ↗</a></header>
<main>
<section class="intro" aria-labelledby="title"><div>
<p class="eyebrow">THE FILM ROOM <span>/</span> FIXTURE 014</p>
<h1 id="title">Find the miss.</h1>
<p class="brief">From the basketball film-room idea: rewind one mistake, then check whether the next version repeats it.</p>
</div><aside class="scope"><b>SYNTHETIC FIXTURE</b><p>These saved frames contain a bottle and a cup, not basketball footage. The comparison checks the replay workflow, not real model accuracy.</p></aside></section>
<div class="workbench">
<nav class="reel" aria-label="Frame reel"><h2>Frame reel <span>$total frames</span></h2><ol>$reel</ol></nav>
<section class="review" id="frame-review" aria-labelledby="frame-title" tabindex="-1">
<div class="console"><div><p class="eyebrow">FRAME $number / $total</p><h2 id="frame-title">$title</h2></div><nav class="controls" aria-label="Frame controls">$prev$next$toggle</nav></div>
<div class="pair">$cameras</div>
<details><summary>Evidence receipt</summary>
<dl class="receipt"><div><dt>Frame ID</dt><dd><code>$id</code></dd></div><div><dt>PNG digest</dt><dd><code>$hash</code></dd></div><div><dt>Source</dt><dd><a href="https://github.com/rvsin8/failureloop/tree/main/examples/fixture-evidence">Retained fixture and evaluator output ↗</a></dd></div></dl>
<p>The build checks the saved inputs against their manifest. It does not fit, rerun, or score a detector.</p></details></section>
</div></main><footer><span>FAILURELOOP / REVIEW BUILD</span><span>No upload. No detector running.</span></footer>
</body></html>
HTML
}

make_path("$out/images");
write_bytes("$out/court.css",read_bytes("$Bin/court.css"));
for my $hash (sort keys %images) { write_bytes("$out/images/$hash.png",$images{$hash}); }
for my $i (0 .. $#$annotations) {
    for my $flag (0,1) {
        my $name = link_to($i,$flag);
        $name =~ s/#.*//;
        write_bytes("$out/$name",encode('UTF-8',render($i,$flag)));
    }
}
write_bytes("$out/index.html",encode('UTF-8',render(0,1)));
print "Rendered ".(2*@$annotations)." frame/overlay views and an index in $out\n";
