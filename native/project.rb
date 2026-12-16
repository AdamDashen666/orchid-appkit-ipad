require 'xcodeproj'
require 'fileutils'
root=File.expand_path('work/Orchard')
FileUtils.mkdir_p(root)
FileUtils.cp('native/ScoreStandard.swift',root+'/Score.swift')
FileUtils.cp('native/WindowInteractive.m',root+'/Window.m')
File.write(root+'/Excluded.swift', "#error(\"The project does not select this file\")\n")
Dir.chdir(root) do
  p=Xcodeproj::Project.new('Orchard.xcodeproj')
  t=p.new_target(:application,'Orchard',:ios,'17.0')
  t.add_file_references([p.main_group.new_file('Score.swift'),p.main_group.new_file('Window.m')])
  p.main_group.new_file('Excluded.swift')
  t.frameworks_build_phase.files.to_a.each(&:remove_from_project)
  t.build_configurations.each do |c|
    s=c.build_settings
    s['PRODUCT_NAME']='Orchard'
    s['PRODUCT_BUNDLE_IDENTIFIER']='org.localtest.orchardreference'
    s['TARGETED_DEVICE_FAMILY']='2'
    s['SWIFT_VERSION']='5.0'
    s['SWIFT_OPTIMIZATION_LEVEL']='-O'
    s['GENERATE_INFOPLIST_FILE']='YES'
    s['INFOPLIST_KEY_UILaunchScreen_Generation']='YES'
    s['CLANG_ENABLE_OBJC_ARC']='NO'
    s['OTHER_LDFLAGS']=['$(inherited)','-framework','UIKit','-framework','Foundation']
    s['CLANG_ENABLE_MODULES']='NO'
  end
  p.save
  scheme=Xcodeproj::XCScheme.new
  scheme.add_build_target(t)
  scheme.set_launch_target(t)
  scheme.save_as(p.path,'Orchard',true)
end
